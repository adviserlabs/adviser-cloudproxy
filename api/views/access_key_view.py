from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from drf_spectacular.utils import extend_schema
from ..services import aws_service
from ..serializers import AccessKeyResponseSerializer
from ..utils import get_user_id_from_request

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
    def get(self, request):
        # Get user ID from request using helper function
        user_id = get_user_id_from_request(request)
        try:
            aws_credentials = aws_service.get_aws_credentials(user_id)
            serializer = AccessKeyResponseSerializer(aws_credentials)
            return Response(serializer.data)
        except Exception as e:
            return Response(
                {"error": f"Failed to get AWS credentials: {str(e)}"}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )