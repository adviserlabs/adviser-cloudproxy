from api.middlewares.check_activated_user import check_activated_user
from api.middlewares.check_payment_info import check_payment_info
from api.serializers import ClusterSerializer
from api.services import cluster_service
from api.utils import get_user_id_from_request
from api.utils.logger import get_structured_logger
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView


class UserClusterView(APIView):
    """
    Get cluster information for a user.

    This endpoint returns information about a specific cluster.
    """
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="user_cluster_detail",
        responses={200: {"type": "object", "properties": {"cluster": {"$ref": "#/components/schemas/Cluster"}}}},
        parameters=[
            OpenApiParameter(
                name="cluster_id",
                description="The ID of the cluster to retrieve",
                required=True,
                type=int,
                location=OpenApiParameter.PATH
            )
        ],
        description="Get information about a specific cluster"
    )
    @method_decorator(check_activated_user)
    @method_decorator(check_payment_info)
    def get(self, request, cluster_id):
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        user_id = get_user_id_from_request(logger, request)

        try:
            # Get cluster by ID for this user
            logger.debug("Getting cluster details")
            cluster = cluster_service.get_cluster_by_id(cluster_id, user_id)

            # Serialize the cluster
            cluster_serializer = ClusterSerializer(cluster)

            return Response({"cluster": cluster_serializer.data})
        except Exception as e:
            logger.error("Failed to get cluster", error=str(e))
            return Response( {"error": "Failed to get cluster"}, status=status.HTTP_404_NOT_FOUND)
