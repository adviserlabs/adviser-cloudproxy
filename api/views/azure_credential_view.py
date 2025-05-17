from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from ..services import azure_service

class AzureCredentialView(APIView):
    """
    Get Azure credentials for the authenticated user.
    
    Returns Azure credentials that can be used to interact with Azure services.
    """
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        user_id = request.auth.payload.get('sub')
        try:
            azure_credentials = azure_service.get_azure_credentials(user_id)
            return Response(azure_credentials)
        except Exception as e:
            return Response(
                {"error": f"Failed to get Azure credentials: {str(e)}"}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )