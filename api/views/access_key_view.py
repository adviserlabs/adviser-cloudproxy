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
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        # Debug authentication information
        logger.debug("Auth type", auth_type=type(request.auth))
        logger.debug("Auth content", auth_content=request.auth)
        logger.debug("User type", user_type=type(request.user))
        logger.debug("User content", user_content=request.user)

        user_id = get_user_id_from_request(logger, request)

        # Get the user's organization from the database using Django ORM
        try:
            org = User.objects.select_related('org').get(id=user_id).org
            logger.context(org_id=org.id, user_id=user_id)
        except User.DoesNotExist as e:
            logger.error("User not found", error=str(e), user_id=user_id)
            return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)

        try:
            aws_credentials = aws_service.get_credentials(logger, org)
            serializer = AccessKeyResponseSerializer(aws_credentials)
            return Response(serializer.data)
        except Exception as e:
            # Log the detailed error with traceback
            logger.error("Failed to get AWS credentials", error=str(e))
            logger.error("Traceback", traceback=traceback.format_exc())
            return Response(
                {"error": f"Failed to get AWS credentials: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
