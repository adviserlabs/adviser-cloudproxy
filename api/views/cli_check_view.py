from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from drf_spectacular.utils import extend_schema, OpenApiParameter
from datetime import datetime, timezone, timedelta
import traceback
from ..utils.logger import get_structured_logger
from ..serializers import CliCheckRequestSerializer, CliCheckResponseSerializer

logger = get_structured_logger()

class CliCheckView(APIView):
    """CLI version check endpoint that compares build date with current time."""
    authentication_classes = []
    permission_classes = []

    def _check_build_date(self, request):
        """Common logic for checking build date from either GET params or POST body."""
        try:
            # Try to get build_date from query params first (GET), then from request body (POST)
            build_date_str = request.query_params.get('build_date')
            if not build_date_str and hasattr(request, 'data'):
                build_date_str = request.data.get('build_date')

            if not build_date_str:
                return Response(
                    "Missing required parameter: build_date",
                    status=status.HTTP_400_BAD_REQUEST
                )

            try:
                build_date = datetime.fromisoformat(build_date_str.replace('Z', '+00:00'))
            except ValueError:
                return Response(
                    "Invalid build_date format. Expected ISO format like '2025-06-13T22:19:30.382Z'",
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Ensure build_date is timezone aware
            if build_date.tzinfo is None:
                build_date = build_date.replace(tzinfo=timezone.utc)

            # Get current time
            current_time = datetime.now(timezone.utc)

            # Check if build is older than 30 days
            thirty_days_ago = current_time - timedelta(days=30)

            # TODO: Get all builds from s3://adviser-public-bucket and only return outOfDate if there is also a build more recent than the given timestamp.
            if build_date < thirty_days_ago:
                cli_status = "outOfDate"
            else:
                cli_status = "upToDate"

            return Response({"status": cli_status}, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error("Error in CliCheckView", error=str(e), endpoint="/api/v1/cli/check", method=request.method)
            logger.error("CliCheckView traceback", traceback=traceback.format_exc(), endpoint="/api/v1/cli/check", method=request.method)
            return Response(
                f"Internal server error: {str(e)}",
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @extend_schema(
        description="Check if CLI build is up to date based on build timestamp",
        parameters=[
            OpenApiParameter(
                name="build_date",
                location=OpenApiParameter.QUERY,
                required=True,
                type=str,
                description="Build timestamp in ISO format (e.g., 2025-06-13T22:19:30.382Z)"
            )
        ],
        responses={
            200: CliCheckResponseSerializer,
            400: {'type': 'string', 'example': 'Invalid or missing build_date parameter'}
        }
    )
    def get(self, request):
        return self._check_build_date(request)

    @extend_schema(
        description="Check if CLI build is up to date based on build timestamp",
        request=CliCheckRequestSerializer,
        responses={
            200: CliCheckResponseSerializer,
            400: {'type': 'string', 'example': 'Invalid or missing build_date parameter'}
        }
    )
    def post(self, request):
        return self._check_build_date(request)