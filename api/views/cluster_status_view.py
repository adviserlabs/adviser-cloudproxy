from api.middlewares.check_activated_user import check_activated_user
from api.middlewares.check_payment_info import check_payment_info
from api.serializers.cluster_serializer import ClusterStatusUpdateResponseSerializer, ClusterStatusUpdateSerializer
from api.services import cluster_service
from api.utils.logger import get_structured_logger
from django.utils.decorators import method_decorator
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView


class ClusterStatusView(APIView):
    """
    Update the status of a cluster.

    This endpoint updates the status of the specified cluster.
    """
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ClusterStatusUpdateSerializer,
        responses={200: ClusterStatusUpdateResponseSerializer},
        parameters=[
            OpenApiParameter(
                name="cluster_id",
                description="The ID of the cluster to update",
                required=True,
                type=int,
                location=OpenApiParameter.PATH
            )
        ],
        description="Update the status of a cluster"
    )
    @method_decorator(check_activated_user)
    @method_decorator(check_payment_info)
    def patch(self, request, cluster_id):
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        try:
            # Validate request data
            serializer = ClusterStatusUpdateSerializer(data=request.data)
            if not serializer.is_valid():
                logger.error(str(serializer.errors))
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            status_value = serializer.validated_data.get('status')

            # Update cluster status
            cluster_service.update_cluster_status(logger, cluster_id, status_value)

            # Serialize and return response
            response_data = {"message": "Cluster status updated"}
            response_serializer = ClusterStatusUpdateResponseSerializer(response_data)
            return Response(response_serializer.data)

        except Exception as e:
            logger.error("Failed to update cluster status", error=str(e))
            return Response( {"error": "Failed to update cluster status"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
