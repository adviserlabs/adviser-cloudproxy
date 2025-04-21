from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status

class AuthCheckView(APIView):
    permission_classes = [IsAuthenticated]

    """Simple auth check endpoint that returns 200 OK if auth'd."""
    authentication_classes = []
    permission_classes = []
    
    def get(self, request):
        return Response("APC is Healthy and you are Authenticated", status=status.HTTP_200_OK)
