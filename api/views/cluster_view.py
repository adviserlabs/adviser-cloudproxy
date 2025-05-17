from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from django.http import Http404
from ..services import cluster_service
from ..serializers import ClusterCreateSerializer
from drf_spectacular.utils import extend_schema, OpenApiParameter

class ClusterView(APIView):
    """
    Manage clusters.
    
    This endpoint creates a new cluster with the specified configuration.
    """
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        request=ClusterCreateSerializer,
        responses={200: dict},
        description="Create a new cluster with the specified configuration"
    )
    def post(self, request):
        user_id = request.auth.payload.get('sub')
        
        try:
            # Get data from request body
            cloud = request.data.get('cloud')
            instance_type = request.data.get('instanceType')
            region = request.data.get('region')
            setup = request.data.get('setup')
            work_dir = request.data.get('workDir')
            status = request.data.get('status', 'PENDING')
            instance_count = request.data.get('instanceCount', 1)
            
            # Validate required fields
            if not all([cloud, instance_type, region, work_dir]):
                return Response(
                    {"error": "Missing required fields"}, 
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Create cluster
            cluster = cluster_service.create_cluster(
                user_id=user_id,
                cloud=cloud,
                instance_type=instance_type,
                region=region,
                setup=setup,
                work_dir=work_dir,
                status=status,
                instance_count=instance_count
            )
            
            return Response({"cluster": cluster})
            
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
        request={"status": str},
        responses={200: dict},
        parameters=[
            OpenApiParameter(
                name="cluster_id",
                description="The ID of the cluster to update",
                required=True,
                type=int
            )
        ],
        description="Update the status of a cluster"
    )
    def patch(self, request, cluster_id):
        try:
            status_value = request.data.get('status')
            if not status_value:
                return Response(
                    {"error": "Status is required"}, 
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Update cluster status
            cluster_service.update_cluster_status(cluster_id, status_value)
            
            return Response({"message": "Cluster status updated"})
            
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
        responses={200: dict},
        parameters=[
            OpenApiParameter(
                name="cluster_id",
                description="The ID of the cluster to retrieve",
                required=True,
                type=int
            )
        ],
        description="Get information about a specific cluster"
    )
    def get(self, request, cluster_id):
        user_id = request.auth.payload.get('sub')
        
        try:
            # Get cluster by ID for this user
            cluster = cluster_service.get_cluster_by_id(cluster_id, user_id)
            
            return Response({"cluster": cluster})
            
        except Exception as e:
            return Response(
                {"error": f"Failed to get cluster: {str(e)}"}, 
                status=status.HTTP_404_NOT_FOUND
            )