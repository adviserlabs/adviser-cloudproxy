from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from django.http import Http404
from django.utils.decorators import method_decorator
from ..services import job_service
from ..utils.logger import get_structured_logger
from ..serializers import (
    JobCreateRequestSerializer, JobCreateResponseSerializer,
    JobStatusUpdateSerializer, JobStatusUpdateResponseSerializer,
    JobBucketUpdateSerializer, JobBucketUpdateResponseSerializer,
    JobAzureStorageUpdateSerializer, JobAzureStorageUpdateResponseSerializer,
    JobSerializer
)
from drf_spectacular.utils import extend_schema, OpenApiParameter
from ..utils import get_user_id_from_request
from ..middlewares.check_activated_user import check_activated_user
from ..middlewares.check_payment_info import check_payment_info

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
    @method_decorator(check_activated_user)
    @method_decorator(check_payment_info)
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
            logger = get_structured_logger()
            logger.error("Failed to create job", user_id=user_id, error=str(e), endpoint="/api/v1/jobs", method="POST")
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
    @method_decorator(check_activated_user)
    @method_decorator(check_payment_info)
    def patch(self, request, job_id):
        logger = get_structured_logger()
        try:
            logger.warning("JobStatusView API called", job_id=job_id, request_data=request.data, endpoint="/api/v1/jobs/{job_id}/status", method="PATCH")
            logger.warning("Request headers", job_id=job_id, headers=dict(request.headers), endpoint="/api/v1/jobs/{job_id}/status", method="PATCH")
            logger.warning("Request user", job_id=job_id, user=getattr(request, 'user', 'Unknown'), endpoint="/api/v1/jobs/{job_id}/status", method="PATCH")

            # Validate request data
            serializer = JobStatusUpdateSerializer(data=request.data)
            if not serializer.is_valid():
                logger.error("JobStatusView validation failed", job_id=job_id, validation_errors=serializer.errors, endpoint="/api/v1/jobs/{job_id}/status", method="PATCH")
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            status_value = serializer.validated_data.get('status')
            logger.warning("JobStatusView updating job status", job_id=job_id, status_value=status_value, endpoint="/api/v1/jobs/{job_id}/status", method="PATCH")

            # Update job status
            job_service.update_job_status(job_id, status_value)

            # Serialize and return response
            response_data = {"message": "Job status updated"}
            response_serializer = JobStatusUpdateResponseSerializer(response_data)
            return Response(response_serializer.data)

        except Exception as e:
            logger.error("Failed to update job status", job_id=job_id, error=str(e), endpoint="/api/v1/jobs/{job_id}/status", method="PATCH")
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
    @method_decorator(check_activated_user)
    @method_decorator(check_payment_info)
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
            logger = get_structured_logger()
            logger.error("Failed to update job bucket name", job_id=job_id, error=str(e), endpoint="/api/v1/jobs/{job_id}/bucket", method="PATCH")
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
            logger = get_structured_logger()
            logger.error("Failed to update job Azure storage", job_id=job_id, error=str(e), endpoint="/api/v1/jobs/{job_id}/azure-storage", method="PATCH")
            return Response(
                {"error": f"Failed to update job Azure storage: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class UserJobsView(APIView):
    """
    Get all jobs for the authenticated user.

    This endpoint returns a list of all jobs created by the authenticated user.
    """
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="since",
                description="Filter jobs created on or after this timestamp (ISO 8601 format)",
                required=False,
                type=str,
                location=OpenApiParameter.QUERY
            )
        ],
        responses={200: JobSerializer(many=True)},
        description="Get all jobs for the authenticated user, optionally filtered by creation date"
    )
    @method_decorator(check_activated_user)
    @method_decorator(check_payment_info)
    def get(self, request):
        try:
            # Get user ID from request
            user_id = get_user_id_from_request(request)

            # Get optional since parameter
            since = request.query_params.get('since')

            # Get all jobs for user
            jobs = job_service.get_jobs_by_user(user_id, since=since)

            # Serialize and return response
            serializer = JobSerializer(jobs, many=True)
            return Response(serializer.data)

        except Exception as e:
            logger = get_structured_logger()
            logger.error("Failed to retrieve jobs", user_id=user_id, error=str(e), endpoint="/api/v1/jobs", method="GET")
            return Response(
                {"error": f"Failed to retrieve jobs: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class UserJobDetailView(APIView):
    """
    Get a specific job for the authenticated user.

    This endpoint returns details of a specific job created by the authenticated user.
    """
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: JobSerializer()},
        parameters=[
            OpenApiParameter(
                name="job_id",
                description="The ID of the job to retrieve",
                required=True,
                type=int,
                location=OpenApiParameter.PATH
            )
        ],
        description="Get a specific job for the authenticated user"
    )
    @method_decorator(check_activated_user)
    @method_decorator(check_payment_info)
    def get(self, request, job_id):
        try:
            # Get user ID from request
            user_id = get_user_id_from_request(request)

            # Get job by ID for user
            job = job_service.get_job_by_id(job_id, user_id)

            # Serialize and return response
            serializer = JobSerializer(job)
            return Response(serializer.data)

        except Exception as e:
            logger = get_structured_logger()
            if "Job not found" in str(e):
                logger.warning("Job not found", job_id=job_id, user_id=user_id, error=str(e), endpoint="/api/v1/jobs/{job_id}", method="GET")
                return Response(
                    {"error": str(e)},
                    status=status.HTTP_404_NOT_FOUND
                )
            logger.error("Failed to retrieve job", job_id=job_id, user_id=user_id, error=str(e), endpoint="/api/v1/jobs/{job_id}", method="GET")
            return Response(
                {"error": f"Failed to retrieve job: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )