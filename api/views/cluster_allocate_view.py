from api.middlewares.check_activated_user import check_activated_user
from api.middlewares.check_payment_info import check_payment_info
from api.serializers import ClusterSerializer
from api.services import cluster_service
from api.utils import get_user_id_from_request
from api.utils.logger import get_structured_logger
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema, OpenApiResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView


class ClusterAllocateView(APIView):
    """
    Allocate a READY cluster for use.

    This endpoint finds a READY cluster owned by the user and changes its status to INUSE.
    """
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="cluster_allocate",
        responses={
            200: {"type": "object", "properties": {"cluster": {"$ref": "#/components/schemas/Cluster"}}},
            404: OpenApiResponse(description="No READY clusters available"),
            500: OpenApiResponse(description="Internal server error")
        },
        description="Allocate a READY cluster for the authenticated user"
    )
    @method_decorator(check_activated_user)
    @method_decorator(check_payment_info)
    def get(self, request):
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        user_id = get_user_id_from_request(logger, request)

        try:
            # Ensure user_id is available
            if not user_id:
                return Response(
                    {"error": "User ID not found in authentication token"},
                    status=status.HTTP_401_UNAUTHORIZED
                )

            # Allocate a READY cluster
            cluster = cluster_service.allocate_cluster(user_id)

            if not cluster:
                return Response(
                    {"error": "No READY clusters available"},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Serialize the cluster
            cluster_serializer = ClusterSerializer(cluster)

            return Response({"cluster": cluster_serializer.data})

        except Exception as e:
            logger.error("Error in ClusterAllocateView", user_id=user_id, error=str(e))
            return Response({"error": "Failed to allocate cluster"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
