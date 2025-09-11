from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from drf_spectacular.utils import extend_schema
import traceback
from ..utils.logger import get_structured_logger
from ..utils import get_user_id_from_request

logger = get_structured_logger()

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

class AuthDebugView(APIView):
    """Debug endpoint to check authentication details."""
    permission_classes = [IsAuthenticated]

    @extend_schema(
        description="Debug endpoint to check authentication details",
        responses={200: {"type": "object"}}
    )
    def get(self, request):
        try:
            # Gather authentication details for debugging
            auth_info = {}

            # Basic auth info
            auth_info["auth_type"] = str(type(request.auth))
            auth_info["auth_str"] = str(request.auth)
            auth_info["user_type"] = str(type(request.user))
            auth_info["user_str"] = str(request.user)

            # Get user ID using the helper
            user_id = get_user_id_from_request(request)
            auth_info["extracted_user_id"] = user_id

            # More detailed inspection
            if hasattr(request.auth, 'payload'):
                auth_info["auth_payload"] = str(request.auth.payload)

            if hasattr(request.user, 'id'):
                auth_info["user_id"] = str(request.user.id)

            if hasattr(request.user, 'payload'):
                auth_info["user_payload"] = str(request.user.payload)

            # Return all the debugging info
            return Response(auth_info)
        except Exception as e:
            logger.error("Error in AuthDebugView", error=str(e), endpoint="/api/v1/auth/debug", method="GET")
            logger.error("AuthDebugView traceback", traceback=traceback.format_exc(), endpoint="/api/v1/auth/debug", method="GET")
            return Response({
                "error": f"Error debugging auth: {str(e)}",
                "traceback": traceback.format_exc()
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
