from api.middlewares.check_activated_user import check_activated_user
from api.middlewares.check_payment_info import check_payment_info
from api.serializers import JobSerializer
from api.services import job_service
from api.utils import get_user_id_from_request
from api.utils.logger import get_structured_logger
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView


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
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        try:
            # Get user ID from request
            user_id = get_user_id_from_request(logger, request)

            # Get optional since parameter
            since = request.query_params.get('since')

            # Get all jobs for user
            jobs = job_service.get_jobs_by_user(user_id, since=since)

            # Serialize and return response
            serializer = JobSerializer(jobs, many=True)
            return Response(serializer.data)

        except Exception as e:
            logger.error("Failed to retrieve jobs", error=str(e))
            return Response({"error": "Failed to retrieve jobs"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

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
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        try:
            # Get user ID from request
            user_id = get_user_id_from_request(logger, request)

            # Get job by ID for user
            job = job_service.get_job_by_id(job_id, user_id)

            # Serialize and return response
            serializer = JobSerializer(job)
            return Response(serializer.data)

        except Exception as e:
            if "Job not found" in str(e):
                logger.warning("Job not found", error=str(e))
                return Response({"error": "Job not found"}, status=status.HTTP_404_NOT_FOUND)
            logger.error("Failed to retrieve job", error=str(e))
            return Response({"error": "Failed to retrieve job"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
