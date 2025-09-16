from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.http import StreamingHttpResponse
from ..serializers import ClusterDeleteSerializer
from ..utils.logger import get_structured_logger, filter_subprocess_output_regex
from ..utils.pool_runner import run_with_env_cluster_delete
from .. import process_pool
import os
import subprocess
from threading import Thread
import requests
from ..services import aws_service, azure_service, cluster_service, job_service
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
            logger = get_structured_logger()
            # Get AWS credentials from local service
            try:
                user_id = get_user_id_from_request(request)
                aws_credentials = aws_service.get_aws_credentials(user_id)
                logger.info("AWS credentials retrieved", cluster_id=cluster_id, user_id=user_id, endpoint="/api/v1/clusters/{cluster_id}", method="DELETE")
            except Exception as e:
                logger.error("Failed to get AWS credentials", cluster_id=cluster_id, user_id=user_id, error=str(e), endpoint="/api/v1/clusters/{cluster_id}", method="DELETE")
                return Response(status=status.HTTP_404_NOT_FOUND)

            # Get Azure credentials from local service
            try:
                azure_credentials = azure_service.get_azure_credentials(user_id)
            except Exception as e:
                logger.error("Failed to get Azure credentials", cluster_id=cluster_id, user_id=user_id, error=str(e), endpoint="/api/v1/clusters/{cluster_id}", method="DELETE")
                return Response({"error": "Failed to get Azure credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            env_vars = {"AWS_ACCESS_KEY_ID": aws_credentials['accessKeyId'],
                        "AWS_SECRET_ACCESS_KEY": aws_credentials['secretAccessKey'],
                        "AWS_SESSION_TOKEN": aws_credentials['sessionToken'],
                        "AZURE_TENANT_ID": azure_credentials['azureTenantId'],
                        "AZURE_CLIENT_ID": azure_credentials['azureClientId'],
                        "AZURE_CLIENT_SECRET": azure_credentials['azureClientSecret'],
                        "AZURE_SUBSCRIPTION_ID": azure_credentials['azureSubscriptionId'],
                        }

            # Get cluster info from local database (organization-level access)
            try:
                cluster_info = cluster_service.get_cluster_by_id_for_org(cluster_id, user_id)
                logger.info("Cluster info retrieved", cluster_id=cluster_id, cluster_name=cluster_info.get('name'), user_id=user_id, endpoint="/api/v1/clusters/{cluster_id}", method="DELETE")
            except Exception as e:
                logger.error("Failed to get cluster info", cluster_id=cluster_id, user_id=user_id, error=str(e), endpoint="/api/v1/clusters/{cluster_id}", method="DELETE")
                return Response(status=status.HTTP_404_NOT_FOUND)

            def on_process_complete():
                # This function will be called after the process completes
                logger.info("Cluster deletion process completed", cluster_id=cluster_id, cluster_name=cluster_info['name'], user_id=user_id, endpoint="/api/v1/clusters/{cluster_id}", method="DELETE")

                # Use atomic transaction to ensure consistent state during cluster cleanup
                from django.db import transaction
                try:
                    with transaction.atomic():
                        # First, update the cluster status to 'DELETED' to prevent race conditions
                        cluster_service.update_cluster_status(cluster_id, "DELETED")
                        logger.info("Cluster status updated to DELETED", cluster_id=cluster_id, user_id=user_id, endpoint="/api/v1/clusters/{cluster_id}", method="DELETE")

                        # Then kill all jobs associated with this cluster
                        killed_jobs_count = job_service.kill_jobs_for_cluster(cluster_id)
                        logger.info("Jobs killed for deleted cluster", cluster_id=cluster_id, jobs_killed=killed_jobs_count, user_id=user_id, endpoint="/api/v1/clusters/{cluster_id}", method="DELETE")

                except Exception as e:
                    logger.error("Failed to complete cluster deletion cleanup",
                               cluster_id=cluster_id,
                               user_id=user_id,
                               error=str(e),
                               endpoint="/api/v1/clusters/{cluster_id}",
                               method="DELETE")
                    # Even if cleanup fails, the actual cluster is already deleted by SkyPilot
                    # Try to at least mark the cluster as deleted
                    try:
                        cluster_service.update_cluster_status(cluster_id, "DELETED")
                        logger.info("Fallback: Cluster status updated to DELETED after cleanup failure",
                                   cluster_id=cluster_id,
                                   user_id=user_id,
                                   endpoint="/api/v1/clusters/{cluster_id}",
                                   method="DELETE")
                    except Exception as fallback_error:
                        logger.error("Critical: Failed to mark cluster as DELETED even in fallback",
                                   cluster_id=cluster_id,
                                   user_id=user_id,
                                   error=str(fallback_error),
                                   endpoint="/api/v1/clusters/{cluster_id}",
                                   method="DELETE")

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
                    filtered_line = filter_subprocess_output_regex(line)
                    if filtered_line.strip():
                        yield f"{filtered_line.strip()}\n"

            return StreamingHttpResponse(log_stream(), content_type='text/plain')
        else:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
