import os
import subprocess

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.http import StreamingHttpResponse
from ..serializers import ClusterDeleteSerializer
from ..utils.logger import get_structured_logger, filter_subprocess_output_regex
from threading import Thread
from ..services import aws_service, azure_service, cluster_service, job_service
from ..utils import get_user_id_from_request
from drf_spectacular.utils import extend_schema, OpenApiParameter
from drf_spectacular.types import OpenApiTypes
from ..models import User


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
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        serializer = ClusterDeleteSerializer(data=request.data)
        if not serializer.is_valid():
            logger.error(str(serializer.errors))
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user_id = get_user_id_from_request(logger, request)

        # Get the user's organization from the database using Django ORM
        try:
            org = User.objects.select_related('org').get(id=user_id).org
            logger.context(org_id=org.id, user_id=user_id)
        except User.DoesNotExist as e:
            logger.error("User not found", error=str(e), user_id=user_id)
            return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)

        # Get AWS credentials from local service
        try:
            aws_credentials = aws_service.get_credentials(logger, org)
            logger.info("AWS credentials retrieved")
        except Exception as e:
            logger.error("Failed to get AWS credentials", error=str(e))
            return Response({"error": "Failed to get AWS credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # Get Azure credentials from local service
        try:
            azure_credentials = azure_service.get_credentials(logger, org)
        except Exception as e:
            logger.error("Failed to get Azure credentials", error=str(e))
            return Response({"error": "Failed to get Azure credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        env_vars = {
            "AWS_ACCESS_KEY_ID": aws_credentials['accessKeyId'],
            "AWS_SECRET_ACCESS_KEY": aws_credentials['secretAccessKey'],
            "AWS_SESSION_TOKEN": aws_credentials['sessionToken'],
            "AZURE_TENANT_ID": azure_credentials['azureTenantId'],
            "AZURE_CLIENT_ID": azure_credentials['azureClientId'],
            "AZURE_CLIENT_SECRET": azure_credentials['azureClientSecret'],
            "AZURE_SUBSCRIPTION_ID": azure_credentials['azureSubscriptionId'],
        }

        # Get cluster info from local database (organization-level access)
        try:
            cluster_info = cluster_service.get_cluster_by_id_for_org(cluster_id, org.id)
            logger.info("Cluster info retrieved", cluster_name=cluster_info.get('name'))
        except Exception as e:
            logger.error("Failed to get cluster info", error=str(e))
            return Response(status=status.HTTP_404_NOT_FOUND)

        def on_process_complete():
            # This function will be called after the process completes
            logger.info("Cluster deletion process completed", cluster_name=cluster_info['name'])

            # Use atomic transaction to ensure consistent state during cluster cleanup
            from django.db import transaction
            try:
                with transaction.atomic():
                    # First, update the cluster status to 'DELETED' to prevent race conditions
                    cluster_service.update_cluster_status(logger, cluster_id, "DELETED")
                    logger.info("Cluster status updated to DELETED")

                    # Then kill all jobs associated with this cluster
                    killed_jobs_count = job_service.kill_jobs_for_cluster(logger, cluster_id)
                    logger.info("Jobs killed for deleted cluster", killed_jobs_count=killed_jobs_count)

            except Exception as e:
                logger.error("Failed to complete cluster deletion cleanup", error=str(e))
                # Even if cleanup fails, the actual cluster is already deleted by SkyPilot
                # Try to at least mark the cluster as deleted
                try:
                    cluster_service.update_cluster_status(logger, cluster_id, "DELETED")
                    logger.info("Fallback: Cluster status updated to DELETED after cleanup failure")
                except Exception as e:
                    logger.error("Critical: Failed to mark cluster as DELETED even in fallback", error=str(e))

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
