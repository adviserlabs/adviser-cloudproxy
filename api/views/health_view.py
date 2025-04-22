from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

class HealthCheckView(APIView):
    """Simple health check endpoint that returns 200 OK."""
    authentication_classes = []
    permission_classes = []
    
    def get(self, request):
        return Response("ACP is Healthy", status=status.HTTP_200_OK)
