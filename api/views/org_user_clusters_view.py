from api.middlewares.check_activated_user import check_activated_user
from api.middlewares.check_payment_info import check_payment_info
from api.serializers import ClusterSerializer
from api.services import cluster_service
from api.utils import get_user_id_from_request
from api.utils.logger import get_structured_logger
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView


class OrgUserClustersView(APIView):
    """
    List all clusters for a specific user in an organization.

    This endpoint returns a list of all clusters for a specific user within the organization.
    Requires admin privileges.
    """
    permission_classes = [IsAuthenticated, IsAdminUser]

    @extend_schema(
        operation_id="org_user_clusters_list",
        responses={
            200: {"type": "object", "properties": {"clusters": {"type": "array", "items": {"$ref": "#/components/schemas/Cluster"}}}},
            403: OpenApiResponse(description="Permission denied"),
            500: OpenApiResponse(description="Internal server error")
        },
        parameters=[
            OpenApiParameter(
                name="user_id",
                description="The ID of the user whose clusters to retrieve",
                required=True,
                type=str,
                location=OpenApiParameter.PATH
            ),
            OpenApiParameter(
                name="include_deleted",
                description="Whether to include deleted clusters in the results",
                required=False,
                type=bool,
                location=OpenApiParameter.QUERY
            )
        ],
        description="Get a list of all clusters for a specific user within the organization"
    )
    @method_decorator(check_activated_user)
    @method_decorator(check_payment_info)
    def get(self, request, user_id):
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        admin_user_id = get_user_id_from_request(logger, request)
        include_deleted = request.query_params.get('include_deleted', 'false').lower() == 'true'

        try:
            # Ensure admin_user_id is available
            if not admin_user_id:
                return Response(
                    {"error": "User ID not found in authentication token"},
                    status=status.HTTP_401_UNAUTHORIZED
                )

            # Get all clusters for the specified user in the admin's organization
            clusters = cluster_service.get_clusters_for_org_user(admin_user_id, user_id, include_deleted)

            # Serialize the clusters
            cluster_serializer = ClusterSerializer(clusters, many=True)

            return Response({"clusters": cluster_serializer.data})

        except Exception as e:
            logger.error("Error in OrgUserClustersView", admin_user_id=admin_user_id, target_user_id=user_id, error=str(e))
            return Response({"error": "Failed to get clusters"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
