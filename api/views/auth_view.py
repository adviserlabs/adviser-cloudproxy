import json
import requests
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework import status
from rest_framework.exceptions import ValidationError, AuthenticationFailed, NotFound
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiResponse, OpenApiExample, inline_serializer
from rest_framework import serializers
from ..utils.logger import LoggerSingleton

logger = LoggerSingleton.get_logger()

class AuthCheckView(APIView):
    """Simple auth check endpoint that returns 200 OK if auth'd."""
    permission_classes = [IsAuthenticated]

    @extend_schema(
        description="Authentication check endpoint to verify valid authentication; this is used to be sure the client is authenticated and has no side-effects",
        responses={200: {'type': 'string', 'example': 'ACP is Healthy and you are Authenticated'}}
    )
    def get(self, request):
        return Response("ACP is Healthy and you are Authenticated", status=status.HTTP_200_OK)

class LoginRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)
    password = serializers.CharField(required=True, write_only=True)

class LoginResponseSerializer(serializers.Serializer):
    message = serializers.CharField()
    accessToken = serializers.CharField()
    tokenType = serializers.CharField()
    refreshToken = serializers.CharField()
    expiresIn = serializers.IntegerField(required=False)
    user = serializers.JSONField()

class RefreshTokenRequestSerializer(serializers.Serializer):
    refreshToken = serializers.CharField(required=True)

class RefreshTokenResponseSerializer(serializers.Serializer):
    message = serializers.CharField()
    accessToken = serializers.CharField()
    refreshToken = serializers.CharField()

class RevokeTokenRequestSerializer(serializers.Serializer):
    refreshToken = serializers.CharField(required=True)

class RevokeTokenResponseSerializer(serializers.Serializer):
    message = serializers.CharField()

class LoginView(APIView):
    """Login endpoint to authenticate users and return tokens."""
    authentication_classes = []  # Explicitly set empty authentication classes
    permission_classes = [AllowAny]  # Allow any user, authenticated or not
    
    @extend_schema(
        description="Login a user by calling Auth0 API",
        request=LoginRequestSerializer,
        responses={
            200: LoginResponseSerializer,
            400: OpenApiResponse(description="Bad request"),
            404: OpenApiResponse(description="User not found"),
            500: OpenApiResponse(description="Internal server error"),
        }
    )
    def post(self, request):
        serializer = LoginRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({"error": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
            
        email = serializer.validated_data.get('email')
        password = serializer.validated_data.get('password')
        
        logger.debug(f"login user={email}")
        
        # In a real implementation, this would check against a database
        # For now, we'll mock finding a user
        # Mock user fetching from database - in a real implementation, this would check database
        try:
            # This would be a database lookup in a real implementation
            # user = await prisma.user.findUnique...
            # Instead, we'll directly try auth0 authentication
            
            response = requests.post(
                f"{settings.AUTH0_ISSUER}/oauth/token",
                json={
                    "grant_type": "password",
                    "client_id": settings.AUTH0_CLIENT_ID,
                    "client_secret": settings.AUTH0_CLIENT_SECRET,
                    "username": email,
                    "password": password,
                    "audience": settings.AUTH0_AUDIENCE,
                    "scope": "offline_access",
                }
            )
            
            if response.status_code == 404:
                return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)
                
            if response.status_code == 403:
                return Response({"error": "User is not activated"}, status=status.HTTP_403_FORBIDDEN)
                
            if response.status_code >= 400:
                logger.error(f"Auth0 authentication failed: {response.status_code} - {response.text}")
                
                # Get detailed error info from Auth0 response
                error_data = {}
                try:
                    error_data = response.json()
                except:
                    error_data = {"text": response.text}
                
                if response.status_code == 401:
                    return Response({
                        "error": "Auth0 authentication failed", 
                        "details": error_data
                    }, status=status.HTTP_401_UNAUTHORIZED)
                    
                return Response({
                    "error": "Auth0 request failed", 
                    "status": response.status_code,
                    "details": error_data
                }, status=status.HTTP_400_BAD_REQUEST)
                
            auth_data = response.json()
            
            logger.info(f"Auth0 Response after login: {auth_data}")
            
            # In a real implementation, we would get user details from the database
            # For now, we'll just create a mock user response
            user = {
                "id": email,  # This would normally be a user ID 
                "email": email,
                "name": email.split('@')[0],  # Just using part of email as name
                "organization": {
                    "name": "Default Organization"
                }
            }
            
            return Response({
                "message": "Login successful",
                "accessToken": auth_data.get("access_token"),
                "tokenType": auth_data.get("token_type", "Bearer"),
                "refreshToken": auth_data.get("refresh_token"),
                "expiresIn": auth_data.get("expires_in"),
                "user": user
            }, status=status.HTTP_200_OK)
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Login API call failed, server says: {str(e)}")
            return Response({"error": "Internal Server Error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class RefreshTokenView(APIView):
    """Refresh token endpoint to get a new access token."""
    authentication_classes = []  # Explicitly set empty authentication classes
    permission_classes = [AllowAny]  # Allow any user, authenticated or not
    
    @extend_schema(
        description="Refresh the access token",
        request=RefreshTokenRequestSerializer,
        responses={
            200: RefreshTokenResponseSerializer,
            400: OpenApiResponse(description="Bad request"),
            500: OpenApiResponse(description="Internal server error"),
        }
    )
    def post(self, request):
        serializer = RefreshTokenRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({"error": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
            
        refresh_token = serializer.validated_data.get('refreshToken')
        
        try:
            response = requests.post(
                f"{settings.AUTH0_ISSUER}/oauth/token",
                json={
                    "grant_type": "refresh_token",
                    "client_id": settings.AUTH0_CLIENT_ID,
                    "client_secret": settings.AUTH0_CLIENT_SECRET,
                    "audience": settings.AUTH0_AUDIENCE,
                    "refresh_token": refresh_token,
                }
            )
            
            if response.status_code >= 400:
                if response.status_code == 401:
                    return Response({"error": "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)
                if response.status_code == 400:
                    return Response({"error": "Bad Request"}, status=status.HTTP_400_BAD_REQUEST)
                if response.status_code == 403:
                    return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)
                return Response({"error": "Request Error"}, status=response.status_code)
                
            auth_data = response.json()
            
            logger.info(f"Auth0 Response after refresh token: {auth_data}")
            
            return Response({
                "message": "Refresh token successful",
                "accessToken": auth_data.get("access_token"),
                "refreshToken": auth_data.get("refresh_token"),
            }, status=status.HTTP_200_OK)
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Refresh token API call failed: {str(e)}")
            return Response({"error": "We failed Refreshing your Token."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class RevokeRefreshTokenView(APIView):
    """Revoke refresh token endpoint."""
    authentication_classes = []  # Explicitly set empty authentication classes
    permission_classes = [AllowAny]  # Allow any user, authenticated or not
    
    @extend_schema(
        description="Revoke the refresh token",
        request=RevokeTokenRequestSerializer,
        responses={
            200: RevokeTokenResponseSerializer,
            400: OpenApiResponse(description="Bad request"),
            500: OpenApiResponse(description="Internal server error"),
        }
    )
    def post(self, request):
        serializer = RevokeTokenRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({"error": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
            
        refresh_token = serializer.validated_data.get('refreshToken')
        
        try:
            response = requests.post(
                f"{settings.AUTH0_ISSUER}/oauth/revoke",
                json={
                    "client_id": settings.AUTH0_CLIENT_ID,
                    "client_secret": settings.AUTH0_CLIENT_SECRET,
                    "token": refresh_token,
                }
            )
            
            logger.info(f"Auth0 Response after revoking refresh token: {response.status_code}")
            
            return Response({
                "message": "Refresh token revoked",
            }, status=status.HTTP_200_OK)
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Revoke token API call failed: {str(e)}")
            return Response({"error": "Error revoking token"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
