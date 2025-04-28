from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.http import StreamingHttpResponse
from ..serializers import ClusterDeleteSerializer
from ..utils.logger import LoggerSingleton
from ..utils.pool_runner import run_with_env_cluster_delete
from .. import process_pool
import os
import subprocess
from threading import Thread
import requests

from drf_spectacular.utils import extend_schema, OpenApiParameter
from drf_spectacular.types import OpenApiTypes

class ClusterDeleteView(APIView):
    """
    Delete an existing cloud cluster.

    This endpoint deletes a cluster with the specified ID and streams the operation output back.
    """

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="cluster_id",
                description="The ID of the cluster to delete",
                required=True,
                type=str,
                location=OpenApiParameter.PATH
            )
        ],
        responses={200: OpenApiTypes.STR},
        description="Delete an existing cloud cluster with the specified ID"
    )
    def delete(self, request, cluster_id):
        serializer = ClusterDeleteSerializer(data=request.data)
        if serializer.is_valid():
            logger = LoggerSingleton.get_logger()
            # Get aws credentials from the backend
            BACKEND_URL = os.environ.get("BACKEND_URL", "https://api.adviser.sh")
            aws_credentials_url = f"{BACKEND_URL}/api/v1/access-key"
            response = requests.get(aws_credentials_url, headers={"Authorization": f"Bearer {request.auth}"})
            if response.status_code != 200:
                logger.error(f"Failed to get aws credentials for {cluster_id}")
                return Response(status=status.HTTP_404_NOT_FOUND)
            aws_credentials = response.json()
            logger.info(f"AWS credentials: {aws_credentials}")

            # Get azure credentials from backend
            response = requests.get(f"{BACKEND_URL}/api/v1/get-azure-credential",
                                headers={
                                    "Authorization": f"Bearer {request.auth}"
                                })
            if (response.status_code != 200): 
                logger.error(f"Failed to get Azure credentials: {response.status_code} {response.text}")
                return Response({"error": "Failed to get Azure credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            azure_credentials = response.json()

            env_vars = {"AWS_ACCESS_KEY_ID": aws_credentials['accessKeyId'],
                        "AWS_SECRET_ACCESS_KEY": aws_credentials['secretAccessKey'],
                        "AWS_SESSION_TOKEN": aws_credentials['sessionToken'],
                        "AZURE_TENANT_ID": azure_credentials['azureTenantId'],
                        "AZURE_CLIENT_ID": azure_credentials['azureClientId'],
                        "AZURE_CLIENT_SECRET": azure_credentials['azureClientSecret'],
                        "AZURE_SUBSCRIPTION_ID": azure_credentials['azureSubscriptionId'],
                        }

            # Get cluster info from the backend
            BACKEND_URL = os.environ.get("BACKEND_URL", "https://api.adviser.sh")
            cluster_info_url = f"{BACKEND_URL}/api/v1/users/clusters/{cluster_id}"
            response = requests.get(cluster_info_url, headers={"Authorization": f"Bearer {request.auth}"})
            if response.status_code != 200:
                logger.error(f"Failed to get cluster info for {cluster_id}")
                return Response(status=status.HTTP_404_NOT_FOUND)

            cluster_info = response.json()['cluster']
            logger.info(f"Cluster info: {cluster_info}")

            def on_process_complete():
                # This function will be called after the process completes
                logger.info(f"Cluster deletion process completed for {cluster_info['name']}")

                # Update the cluster status to 'DELETED' via PATCH request
                cluster_status_url = f"{BACKEND_URL}/api/v1/clusters/{cluster_id}/status"
                response = requests.patch(
                    cluster_status_url,
                    json={"status": "DELETED"},
                    headers={
                        "Authorization": f"Bearer {request.auth}"
                    }
                )
                logger.info(f"Cluster status updated to DELETED for {cluster_id}")
                if response.status_code != 200:
                    logger.error(f"Failed to update cluster status to DELETED for {cluster_id}")

            def log_stream():
                process = subprocess.Popen(
                    ["python3", "-u", "api/utils/cluster_delete_worker.py",
                    cluster_info["name"]],
                    env={**os.environ, **env_vars},
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1
                )

                # Start a thread to monitor process completion
                def monitor_process():
                    process.wait()
                    on_process_complete()

                Thread(target=monitor_process, daemon=True).start()

                for line in process.stdout:
                    yield f"{line.strip()}\n"

            return StreamingHttpResponse(log_stream(), content_type='text/plain')
        else:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
