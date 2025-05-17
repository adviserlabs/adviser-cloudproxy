from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from ..services import aws_service

class AccessKeyView(APIView):
    """
    Get AWS credentials for the authenticated user.
    
    Returns temporary AWS credentials that can be used to interact with AWS services.
    """
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        user_id = request.auth.payload.get('sub')
        try:
            aws_credentials = aws_service.get_aws_credentials(user_id)
            return Response(aws_credentials)
        except Exception as e:
            return Response(
                {"error": f"Failed to get AWS credentials: {str(e)}"}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )