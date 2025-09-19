from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny, IsAdminUser
from rest_framework import status
from django.http import Http404
from ..services import cluster_service
from ..serializers import (
    ClusterCreateRequestSerializer, ClusterCreateResponseSerializer,
    ClusterStatusUpdateSerializer, ClusterStatusUpdateResponseSerializer,
    ClusterSerializer
)
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiResponse
from typing import List
from ..utils import get_user_id_from_request
from ..middlewares.check_payment_info import check_payment_info
from ..middlewares.check_activated_user import check_activated_user
from django.utils.decorators import method_decorator

from ..utils.logger import get_structured_logger
logger = get_structured_logger()

class ClusterView(APIView):
    """
    Manage clusters.

    This endpoint creates a new cluster with the specified configuration.
    """
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ClusterCreateRequestSerializer,
        responses={200: ClusterCreateResponseSerializer},
        description="Create a new cluster with the specified configuration"
    )
    @method_decorator(check_activated_user)
    @method_decorator(check_payment_info)
    def post(self, request):
        user_id = get_user_id_from_request(request)

        try:
            # Validate request data
            serializer = ClusterCreateRequestSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            # Get data from validated request
            cloud = serializer.validated_data.get('cloud')
            instance_type = serializer.validated_data.get('instanceType')
            region = serializer.validated_data.get('region')
            setup = serializer.validated_data.get('setup')
            work_dir = serializer.validated_data.get('workDir')
            stores = serializer.validated_data.get('stores')
            status_value = serializer.validated_data.get('status', 'PENDING')
            instance_count = serializer.validated_data.get('instanceCount', 1)

            # Create cluster
            cluster = cluster_service.create_cluster(
                user_id=user_id,
                cloud=cloud,
                instance_type=instance_type,
                region=region,
                setup=setup,
                work_dir=work_dir,
                stores=stores,
                status=status_value,
                instance_count=instance_count
            )

            # Serialize and return response
            response_data = {
                "cluster": cluster,
                "message": "Cluster created"
            }
            response_serializer = ClusterCreateResponseSerializer(response_data)
            return Response(response_serializer.data)

        except Exception as e:
            logger.error("Failed to create cluster", user_id=user_id, error=str(e), endpoint="/api/v1/clusters", method="POST")
            return Response(
                {"error": f"Failed to create cluster: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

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
        try:
            # Validate request data
            serializer = ClusterStatusUpdateSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            status_value = serializer.validated_data.get('status')

            # Update cluster status
            cluster_service.update_cluster_status(cluster_id, status_value)

            # Serialize and return response
            response_data = {"message": "Cluster status updated"}
            response_serializer = ClusterStatusUpdateResponseSerializer(response_data)
            return Response(response_serializer.data)

        except Exception as e:
            logger.error("Failed to update cluster status", cluster_id=cluster_id, error=str(e), endpoint="/api/v1/clusters/{}/status".format(cluster_id), method="PATCH")
            return Response(
                {"error": f"Failed to update cluster status: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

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
        user_id = get_user_id_from_request(request)

        try:
            # Get cluster by ID for this user
            logger.debug("Getting cluster details", cluster_id=cluster_id, user_id=user_id, endpoint="/api/v1/clusters/{}".format(cluster_id), method="GET")
            cluster = cluster_service.get_cluster_by_id(cluster_id, user_id)

            # Serialize the cluster
            cluster_serializer = ClusterSerializer(cluster)

            return Response({"cluster": cluster_serializer.data})

        except Exception as e:
            logger.error("Failed to get cluster", cluster_id=cluster_id, user_id=user_id, error=str(e), endpoint="/api/v1/clusters/{}".format(cluster_id), method="GET")
            return Response(
                {"error": f"Failed to get cluster: {str(e)}"},
                status=status.HTTP_404_NOT_FOUND
            )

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
        user_id = get_user_id_from_request(request)
        include_deleted = request.query_params.get('include_deleted', 'false').lower() == 'true'

        try:
            # Ensure user_id is available
            if not user_id:
                return Response(
                    {"error": "User ID not found in authentication token"},
                    status=status.HTTP_401_UNAUTHORIZED
                )

            # Get all clusters for this user
            clusters = cluster_service.get_clusters_for_user(user_id, include_deleted)

            # Serialize the clusters
            cluster_serializer = ClusterSerializer(clusters, many=True)

            # Return array directly, not wrapped in a "clusters" object
            return Response(cluster_serializer.data)

        except Exception as e:
            logger.error("Error in UserClustersListView", user_id=user_id, error=str(e), endpoint="/api/v1/clusters", method="GET")
            return Response(
                {"error": f"Failed to get clusters: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class OrgClustersView(APIView):
    """
    List all clusters for an organization.

    This endpoint returns a list of all clusters for the authenticated user's organization.
    """
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="org_clusters_list",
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
        description="Get a list of all clusters for the authenticated user's organization"
    )
    @method_decorator(check_activated_user)
    @method_decorator(check_payment_info)
    def get(self, request):
        user_id = get_user_id_from_request(request)
        include_deleted = request.query_params.get('include_deleted', 'false').lower() == 'true'

        try:
            # Ensure user_id is available
            if not user_id:
                return Response(
                    {"error": "User ID not found in authentication token"},
                    status=status.HTTP_401_UNAUTHORIZED
                )

            # Get all clusters for this user's organization
            clusters = cluster_service.get_clusters_for_org(user_id, include_deleted)

            # Serialize the clusters
            cluster_serializer = ClusterSerializer(clusters, many=True)

            # Return array directly, not wrapped in a "clusters" object
            return Response(cluster_serializer.data)

        except Exception as e:
            logger.error("Error in OrgClustersView", user_id=user_id, error=str(e), endpoint="/api/v1/org/clusters", method="GET")
            return Response(
                {"error": f"Failed to get clusters: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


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
        admin_user_id = get_user_id_from_request(request)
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
            logger.error("Error in OrgUserClustersView", admin_user_id=admin_user_id, target_user_id=user_id, error=str(e), endpoint="/api/v1/org/users/{}/clusters".format(user_id), method="GET")
            return Response(
                {"error": f"Failed to get clusters: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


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
        user_id = get_user_id_from_request(request)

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
            logger.error("Error in ClusterAllocateView", user_id=user_id, error=str(e), endpoint="/api/v1/clusters/allocate", method="GET")
            return Response(
                {"error": f"Failed to allocate cluster: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
