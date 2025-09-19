import traceback

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from drf_spectacular.utils import extend_schema
from ..services import aws_service
from ..serializers import AccessKeyResponseSerializer
from ..utils import get_user_id_from_request
from ..utils.logger import get_structured_logger
from django.utils.decorators import method_decorator
from ..middlewares.check_payment_info import check_payment_info
from ..middlewares.check_activated_user import check_activated_user
from ..models import User


logger = get_structured_logger()

class AccessKeyView(APIView):
    """
    Get AWS credentials for the authenticated user.

    Returns temporary AWS credentials that can be used to interact with AWS services.
    """
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: AccessKeyResponseSerializer},
        description="Get AWS credentials for the authenticated user"
    )

    @method_decorator(check_activated_user)
    @method_decorator(check_payment_info)
    def get(self, request):
        # Debug authentication information
        logger.debug("Auth type", auth_type=type(request.auth), endpoint="/api/v1/access-key", method="GET")
        logger.debug("Auth content", auth_content=request.auth, endpoint="/api/v1/access-key", method="GET")
        logger.debug("User type", user_type=type(request.user), endpoint="/api/v1/access-key", method="GET")
        logger.debug("User content", user_content=request.user, endpoint="/api/v1/access-key", method="GET")

        # Get user ID from request using helper function
        user_id = get_user_id_from_request(request)
        logger.debug("User ID extracted", user_id=user_id, endpoint="/api/v1/access-key", method="GET")

        # Get the user's organization from the database using Django ORM
        try:
            user = User.objects.select_related('org').get(id=user_id)
            org = user.org
        except User.DoesNotExist:
            logger.error("User not found", user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
            return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)

        try:
            aws_credentials = aws_service.get_aws_credentials(org)
            serializer = AccessKeyResponseSerializer(aws_credentials)
            return Response(serializer.data)
        except Exception as e:
            # Log the detailed error with traceback
            logger.error("Failed to get AWS credentials", user_id=user_id, error=str(e), endpoint="/api/v1/access-key", method="GET")
            logger.error("Traceback", user_id=user_id, traceback=traceback.format_exc(), endpoint="/api/v1/access-key", method="GET")
            return Response(
                {"error": f"Failed to get AWS credentials: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
