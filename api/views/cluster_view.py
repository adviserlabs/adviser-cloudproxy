from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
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
    def get(self, request, cluster_id):
        user_id = get_user_id_from_request(request)
        
        try:
            # Get cluster by ID for this user
            cluster = cluster_service.get_cluster_by_id(cluster_id, user_id)
            
            # Serialize the cluster
            cluster_serializer = ClusterSerializer(cluster)
            
            return Response({"cluster": cluster_serializer.data})
            
        except Exception as e:
            return Response(
                {"error": f"Failed to get cluster: {str(e)}"}, 
                status=status.HTTP_404_NOT_FOUND
            )
            
class UserClustersListView(APIView):
    """
    List all clusters for a user.
    
    This endpoint returns a list of all clusters for the authenticated user.
    """
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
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
    def get(self, request):
        user_id = get_user_id_from_request(request)
        include_deleted = request.query_params.get('include_deleted', 'false').lower() == 'true'
        
        try:
            # Get all clusters for this user
            clusters = cluster_service.get_clusters_for_user(user_id, include_deleted)
            
            # Serialize the clusters
            cluster_serializer = ClusterSerializer(clusters, many=True)
            
            return Response({"clusters": cluster_serializer.data})
            
        except Exception as e:
            return Response(
                {"error": f"Failed to get clusters: {str(e)}"}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )