from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from django.http import Http404
from ..services import job_service
from ..serializers import (
    JobCreateRequestSerializer, JobCreateResponseSerializer,
    JobStatusUpdateSerializer, JobStatusUpdateResponseSerializer,
    JobBucketUpdateSerializer, JobBucketUpdateResponseSerializer,
    JobAzureStorageUpdateSerializer, JobAzureStorageUpdateResponseSerializer,
    JobSerializer
)
from drf_spectacular.utils import extend_schema, OpenApiParameter
from ..utils import get_user_id_from_request

class JobView(APIView):
    """
    Manage jobs.
    
    This endpoint creates a new job with the specified configuration.
    """
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        request=JobCreateRequestSerializer,
        responses={200: JobCreateResponseSerializer},
        description="Create a new job with the specified configuration"
    )
    def post(self, request):
        user_id = get_user_id_from_request(request)
        
        try:
            # Validate request data
            serializer = JobCreateRequestSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
                
            # Get data from validated request
            run = serializer.validated_data.get('run')
            work_dir = serializer.validated_data.get('workDir')
            setup = serializer.validated_data.get('setup')
            mount = serializer.validated_data.get('mount')
            cloud = serializer.validated_data.get('cloud', 'aws')
            cluster_id = serializer.validated_data.get('clusterId')
            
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
            
            # Serialize and return response
            response_data = {
                "message": "Job created", 
                "job": job
            }
            response_serializer = JobCreateResponseSerializer(response_data)
            return Response(response_serializer.data)
            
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
        request=JobStatusUpdateSerializer,
        responses={200: JobStatusUpdateResponseSerializer},
        parameters=[
            OpenApiParameter(
                name="job_id",
                description="The ID of the job to update",
                required=True,
                type=int,
                location=OpenApiParameter.PATH
            )
        ],
        description="Update the status of a job"
    )
    def patch(self, request, job_id):
        try:
            # Validate request data
            serializer = JobStatusUpdateSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
                
            status_value = serializer.validated_data.get('status')
            
            # Update job status
            job_service.update_job_status(job_id, status_value)
            
            # Serialize and return response
            response_data = {"message": "Job status updated"}
            response_serializer = JobStatusUpdateResponseSerializer(response_data)
            return Response(response_serializer.data)
            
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
        request=JobBucketUpdateSerializer,
        responses={200: JobBucketUpdateResponseSerializer},
        parameters=[
            OpenApiParameter(
                name="job_id",
                description="The ID of the job to update",
                required=True,
                type=int,
                location=OpenApiParameter.PATH
            )
        ],
        description="Update the bucket name for a job"
    )
    def patch(self, request, job_id):
        try:
            # Validate request data
            serializer = JobBucketUpdateSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
                
            bucket_name = serializer.validated_data.get('bucketName')
            
            # Update job bucket name
            job_service.update_job_bucket_name(job_id, bucket_name)
            
            # Serialize and return response
            response_data = {"message": "Added bucket name successfully"}
            response_serializer = JobBucketUpdateResponseSerializer(response_data)
            return Response(response_serializer.data)
            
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
        request=JobAzureStorageUpdateSerializer,
        responses={200: JobAzureStorageUpdateResponseSerializer},
        parameters=[
            OpenApiParameter(
                name="job_id",
                description="The ID of the job to update",
                required=True,
                type=int,
                location=OpenApiParameter.PATH
            )
        ],
        description="Update the Azure storage information for a job"
    )
    def patch(self, request, job_id):
        try:
            # Validate request data
            serializer = JobAzureStorageUpdateSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
                
            storage_account = serializer.validated_data.get('azureStorageAccount')
            resource_group = serializer.validated_data.get('azureStorageResourceGroup')
            
            # Update job Azure storage information
            job_service.update_job_azure_storage(job_id, storage_account, resource_group)
            
            # Serialize and return response
            response_data = {"message": "Job Azure Storage updated"}
            response_serializer = JobAzureStorageUpdateResponseSerializer(response_data)
            return Response(response_serializer.data)
            
        except Exception as e:
            return Response(
                {"error": f"Failed to update job Azure storage: {str(e)}"}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )