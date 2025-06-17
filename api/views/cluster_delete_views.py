from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.http import StreamingHttpResponse
from ..serializers import ClusterDeleteSerializer
from ..utils.logger import LoggerSingleton, filter_subprocess_output, filter_subprocess_output_regex
from ..utils.pool_runner import run_with_env_cluster_delete
from .. import process_pool
import os
import subprocess
from threading import Thread
import requests
from ..services import aws_service, azure_service, cluster_service
from ..utils import get_user_id_from_request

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
            # Get AWS credentials from local service
            try:
                user_id = get_user_id_from_request(request)
                aws_credentials = aws_service.get_aws_credentials(user_id)
                logger.info(f"AWS credentials: {aws_credentials}")
            except Exception as e:
                logger.error(f"Failed to get AWS credentials for {cluster_id}: {str(e)}")
                return Response(status=status.HTTP_404_NOT_FOUND)

            # Get Azure credentials from local service
            try:
                azure_credentials = azure_service.get_azure_credentials(user_id)
            except Exception as e:
                logger.error(f"Failed to get Azure credentials: {str(e)}")
                return Response({"error": "Failed to get Azure credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            env_vars = {"AWS_ACCESS_KEY_ID": aws_credentials['accessKeyId'],
                        "AWS_SECRET_ACCESS_KEY": aws_credentials['secretAccessKey'],
                        "AWS_SESSION_TOKEN": aws_credentials['sessionToken'],
                        "AZURE_TENANT_ID": azure_credentials['azureTenantId'],
                        "AZURE_CLIENT_ID": azure_credentials['azureClientId'],
                        "AZURE_CLIENT_SECRET": azure_credentials['azureClientSecret'],
                        "AZURE_SUBSCRIPTION_ID": azure_credentials['azureSubscriptionId'],
                        }

            # Get cluster info from local database
            try:
                cluster_info = cluster_service.get_cluster_by_id(cluster_id, user_id)
                logger.info(f"Cluster info: {cluster_info}")
            except Exception as e:
                logger.error(f"Failed to get cluster info for {cluster_id}: {str(e)}")
                return Response(status=status.HTTP_404_NOT_FOUND)

            def on_process_complete():
                # This function will be called after the process completes
                logger.info(f"Cluster deletion process completed for {cluster_info['name']}")

                # Update the cluster status to 'DELETED' in local database
                try:
                    cluster_service.update_cluster_status(cluster_id, "DELETED")
                    logger.info(f"Cluster status updated to DELETED for {cluster_id}")
                except Exception as e:
                    logger.error(f"Failed to update cluster status to DELETED for {cluster_id}: {str(e)}")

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
                    if filter_subprocess_output(line):
                        filtered_line = filter_subprocess_output_regex(line)
                        yield f"{filtered_line.strip()}\n"

            return StreamingHttpResponse(log_stream(), content_type='text/plain')
        else:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
