import os

from api.models import Cluster
from api.services import azure_service, cluster_service, job_service
from api.services.aws_service import aws_service
from api.utils import get_org_from_request
from api.utils.logger import get_structured_logger
from django.db import transaction
from drf_spectacular.utils import OpenApiParameter, extend_schema, OpenApiResponse
from private_skypilot import sky
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView


class ClusterView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="id",
                type=int,
                required=True,
                location=OpenApiParameter.PATH,
            )
        ],
        responses={
            204: OpenApiResponse(),
            404: OpenApiResponse(),
            500: OpenApiResponse(),
        }
    )
    def delete(self, request, id: int):
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        try:
            org = get_org_from_request(logger, request)
            logger.context(org_id=org.id)

            try:
                cluster = Cluster.objects.get(id=id, org_id=org.id)
                logger.debug(f"Found cluster {cluster.id}")
            except Cluster.DoesNotExist as e:
                logger.error(f"Failed to find cluster {id}", error=e)
                return Response(status=status.HTTP_404_NOT_FOUND)

            try:
                with transaction.atomic():
                    # First, update the cluster status to 'DELETED' to prevent race conditions
                    cluster_service.update_cluster_status(logger, id, "DELETED")
                    logger.debug("Cluster status updated to DELETED")

                    # Then kill all jobs associated with this cluster
                    killed_jobs_count = job_service.kill_jobs_for_cluster(logger, id)
                    logger.debug("Jobs killed for deleted cluster", killed_jobs_count=killed_jobs_count)
            except Exception as e:
                cluster_service.update_cluster_status(logger, id, "DELETED")
                logger.debug("Fallback: Cluster status updated to DELETED after cleanup error", error=e)
        except Exception as e:
            logger.error("Internal server error", error=e)
            return Response(status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        try:
            env = {}

            if cluster.cloud == "aws":
                credentials = aws_service.get_credentials(logger, org)
                env = {
                    "AWS_ACCESS_KEY_ID": credentials['accessKeyId'],
                    "AWS_SECRET_ACCESS_KEY": credentials['secretAccessKey'],
                    "AWS_SESSION_TOKEN": credentials['sessionToken'],
                }

            if cluster.cloud == "azure":
                credentials = azure_service.get_credentials(logger, org)
                env = {
                    "AZURE_CLIENT_ID": credentials['azureClientId'],
                    "AZURE_CLIENT_SECRET": credentials['azureClientSecret'],
                    "AZURE_TENANT_ID": credentials['azureTenantId'],
                    "AZURE_SUBSCRIPTION_ID": credentials['azureSubscriptionId'],
                }

            # This allows the API server to tear down clusters created with different Azure service principals
            env["SKYPILOT_SKIP_CLOUD_IDENTITY_CHECK"] = "1"

            logger.debug("Deleting SkyPilot cluster", env=env.keys())
            os.environ.update(**env)
            _ = sky.down(cluster_name=cluster.name)
        except Exception as e:
            logger.error("Failed to delete SkyPilot cluster", error=e)

        return Response(status=status.HTTP_204_NO_CONTENT)
