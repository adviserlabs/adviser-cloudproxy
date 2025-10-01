from api.middlewares.check_activated_user import check_activated_user
from api.middlewares.check_payment_info import check_payment_info
from api.serializers import ClusterSerializer
from api.services import cluster_service
from api.utils import get_user_id_from_request
from api.utils.logger import get_structured_logger
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView


class UserClustersListView(APIView):
    # Added unique class identifier for debugging
    """
    List all clusters for a user.

    This endpoint returns a list of all clusters for the authenticated user.
    """
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="user_clusters_list",
        responses={
            200: {"type": "object", "properties": {"clusters": {"type": "array", "items": {"$ref": "#/components/schemas/Cluster"}}}},
            500: OpenApiResponse(description="Internal server error")
        },
        parameters=[
            OpenApiParameter(
                name="include_deleted",
                description="Whether to include deleted clusters in the results",
                required=False,
                type=bool,
                location=OpenApiParameter.QUERY
            )
        ],
        description="Get a list of all clusters for the authenticated user"
    )
    @method_decorator(check_activated_user)
    @method_decorator(check_payment_info)
    def get(self, request):
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        user_id = get_user_id_from_request(logger, request)
        include_deleted = request.query_params.get('include_deleted', 'false').lower() == 'true'

        try:
            # Ensure user_id is available
            if not user_id:
                logger.error("User ID not found in authentication token")
                return Response({"error": "User ID not found in authentication token"}, status=status.HTTP_401_UNAUTHORIZED)

            # Get all clusters for this user
            clusters = cluster_service.get_clusters_for_user(user_id, include_deleted)

            # Serialize the clusters
            cluster_serializer = ClusterSerializer(clusters, many=True)

            # Return array directly, not wrapped in a "clusters" object
            return Response(cluster_serializer.data)

        except Exception as e:
            logger.error("Failed to get clusters", user_id=user_id, error=str(e))
            return Response({"error": "Failed to get clusters"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
