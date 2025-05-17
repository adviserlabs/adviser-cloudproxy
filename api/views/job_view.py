from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from django.http import Http404
from ..services import job_service
from drf_spectacular.utils import extend_schema, OpenApiParameter

class JobView(APIView):
    """
    Manage jobs.
    
    This endpoint creates a new job with the specified configuration.
    """
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        request={
            "run": str,
            "workDir": str,
            "setup": str,
            "mount": str,
            "cloud": str,
            "clusterId": int
        },
        responses={200: dict},
        description="Create a new job with the specified configuration"
    )
    def post(self, request):
        user_id = request.auth.payload.get('sub')
        
        try:
            # Get data from request body
            run = request.data.get('run')
            work_dir = request.data.get('workDir')
            setup = request.data.get('setup')
            mount = request.data.get('mount')
            cloud = request.data.get('cloud')
            cluster_id = request.data.get('clusterId')
            
            # Validate required fields
            if not all([run, work_dir, cluster_id]):
                return Response(
                    {"error": "Missing required fields"}, 
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Create job
            job = job_service.create_job(
                user_id=user_id,
                run=run,
                work_dir=work_dir,
                setup=setup,
                mount=mount,
                cloud=cloud,
                cluster_id=cluster_id
            )
            
            return Response({"message": "Job created", "job": job})
            
        except Exception as e:
            return Response(
                {"error": f"Failed to create job: {str(e)}"}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class JobStatusView(APIView):
    """
    Update the status of a job.
    
    This endpoint updates the status of the specified job.
    """
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        request={"status": str},
        responses={200: dict},
        parameters=[
            OpenApiParameter(
                name="job_id",
                description="The ID of the job to update",
                required=True,
                type=int
            )
        ],
        description="Update the status of a job"
    )
    def patch(self, request, job_id):
        try:
            status_value = request.data.get('status')
            if not status_value:
                return Response(
                    {"error": "Status is required"}, 
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Update job status
            job_service.update_job_status(job_id, status_value)
            
            return Response({"message": "Job status updated"})
            
        except Exception as e:
            return Response(
                {"error": f"Failed to update job status: {str(e)}"}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class JobBucketView(APIView):
    """
    Update the bucket name for a job.
    
    This endpoint updates the bucket name of the specified job.
    """
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        request={"bucketName": str},
        responses={200: dict},
        parameters=[
            OpenApiParameter(
                name="job_id",
                description="The ID of the job to update",
                required=True,
                type=int
            )
        ],
        description="Update the bucket name for a job"
    )
    def patch(self, request, job_id):
        try:
            bucket_name = request.data.get('bucketName')
            if not bucket_name:
                return Response(
                    {"error": "Bucket name is required"}, 
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Update job bucket name
            job_service.update_job_bucket_name(job_id, bucket_name)
            
            return Response({"message": "Added bucket name successfully"})
            
        except Exception as e:
            return Response(
                {"error": f"Failed to update job bucket name: {str(e)}"}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class JobAzureStorageView(APIView):
    """
    Update the Azure storage information for a job.
    
    This endpoint updates the Azure storage account and resource group for the specified job.
    """
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        request={
            "azureStorageAccount": str,
            "azureStorageResourceGroup": str
        },
        responses={200: dict},
        parameters=[
            OpenApiParameter(
                name="job_id",
                description="The ID of the job to update",
                required=True,
                type=int
            )
        ],
        description="Update the Azure storage information for a job"
    )
    def patch(self, request, job_id):
        try:
            storage_account = request.data.get('azureStorageAccount')
            resource_group = request.data.get('azureStorageResourceGroup')
            
            if not storage_account or not resource_group:
                return Response(
                    {"error": "Azure storage account and resource group are required"}, 
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Update job Azure storage information
            job_service.update_job_azure_storage(job_id, storage_account, resource_group)
            
            return Response({"message": "Job Azure Storage updated"})
            
        except Exception as e:
            return Response(
                {"error": f"Failed to update job Azure storage: {str(e)}"}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )