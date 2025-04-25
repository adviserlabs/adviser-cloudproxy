from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from drf_spectacular.utils import extend_schema

class HealthCheckView(APIView):
    """Simple health check endpoint that returns 200 OK."""
    authentication_classes = []
    permission_classes = []

    @extend_schema(
        description="Health check endpoint to verify the API is running; this is used for Load Balancers or clients to see if the server is running at all",
        responses={200: {'type': 'string', 'example': 'ACP is Healthy'}}
    )
    def get(self, request):
        return Response("ACP is Healthy", status=status.HTTP_200_OK)
