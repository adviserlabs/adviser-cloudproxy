from api.middlewares.check_activated_user import check_activated_user
from api.middlewares.check_payment_info import check_payment_info
from api.serializers import AzureCredentialResponseSerializer
from api.services import azure_service
from api.utils import get_org_from_request
from api.utils.logger import get_structured_logger
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView


class AzureCredentialView(APIView):
    """
    Get Azure credentials for the authenticated user.

    Returns Azure credentials that can be used to interact with Azure services.
    """
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: AzureCredentialResponseSerializer},
        description="Get Azure credentials for the authenticated user"
    )
    @method_decorator(check_activated_user)
    @method_decorator(check_payment_info)
    def get(self, request):
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        org = get_org_from_request(logger, request)
        try:
            azure_credentials = azure_service.get_credentials(logger, org)
            serializer = AzureCredentialResponseSerializer(azure_credentials)
            return Response(serializer.data)
        except Exception as e:
            logger.error("Failed to get Azure credentials", error=str(e), org_id=org.id)
            return Response({"error": "Failed to get Azure credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
