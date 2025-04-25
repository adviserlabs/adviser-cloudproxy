from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from drf_spectacular.utils import extend_schema

class AuthCheckView(APIView):
    """Simple auth check endpoint that returns 200 OK if auth'd."""
    authentication_classes = []
    permission_classes = [IsAuthenticated]

    @extend_schema(
        description="Authentication check endpoint to verify valid authentication; this is used to be sure the client is authenticated and has no side-effects",
        responses={200: {'type': 'string', 'example': 'ACP is Healthy and you are Authenticated'}}
    )
    def get(self, request):
        return Response("ACP is Healthy and you are Authenticated", status=status.HTTP_200_OK)
