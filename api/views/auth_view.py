import json
import requests
from django.conf import settings
from django.utils.decorators import method_decorator
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework import status
from rest_framework.exceptions import ValidationError, AuthenticationFailed, NotFound
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiResponse, OpenApiExample, inline_serializer
from rest_framework import serializers
from ..utils.logger import LoggerSingleton
from ..middlewares.check_activated_user import check_activated_user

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
        
        logger.info(f"Login attempt for user: {email}")
        logger.debug(f"Login initiated user={email}, password received")
        
        try:
            # Query the database to find user with the provided email
            from sqlalchemy import text
            from ..services.database import get_db
            
            db = next(get_db())
            query = text("""
                SELECT 
                    u.id, 
                    u.email, 
                    u.name, 
                    u.status,
                    o.name as org_name, 
                    o.stripe_customer_id 
                FROM 
                    user u
                JOIN 
                    organization o ON u.org_id = o.id
                WHERE 
                    u.email = :email
            """)
            
            result = db.execute(query, {"email": email}).fetchone()
            
            if not result:
                logger.warning(f"User not found in database: {email}")
                return Response({"error": "Not in Adviser Systems. Sign up first?"}, status=status.HTTP_404_NOT_FOUND)
            
            logger.debug(f"User found in database: {email}, status: {result.status}")
            
            db_user = {
                "id": result.id,
                "email": result.email,
                "name": result.name,
                "status": result.status,
                "organization": {
                    "name": result.org_name,
                    "stripe_customer_id": result.stripe_customer_id
                }
            }
            
            # Check and update user activation status during login
            user_status = db_user["status"]
            logger.debug(f"User {email} status check: '{user_status}' (type: {type(user_status)})")
            
            if user_status != "ACTIVE":
                if user_status is None or user_status == "":
                    logger.warning(f"User {email} has null/empty status - signup may have failed to set status")
                    return Response({"error": "Account status not set. Please contact support or try signing up again."}, status=status.HTTP_403_FORBIDDEN)
                elif user_status == "PENDING":
                    logger.info(f"User {email} has PENDING status - checking Auth0 email verification")
                    
                    # Check Auth0 email verification and update status if verified
                    updated_status = self._check_and_update_user_activation(email, db_user["id"])
                    if updated_status == "ACTIVE":
                        db_user["status"] = "ACTIVE"
                        logger.info(f"User {email} status updated to ACTIVE during login")
                    else:
                        logger.warning(f"User {email} email is not verified in Auth0")
                        return Response({"error": "Check email for Activation Code before logging in."}, status=status.HTTP_403_FORBIDDEN)
                else:
                    logger.warning(f"User {email} has unexpected status: '{user_status}'")
                    return Response({"error": f"Account status is '{user_status}'. Please contact support."}, status=status.HTTP_403_FORBIDDEN)
            
            # Call Auth0 API to authenticate the user and get tokens
            logger.debug(f"Calling Auth0 authentication for user: {email}")
            logger.debug(f"Auth0 endpoint: {settings.AUTH0_ISSUER}/oauth/token")
            logger.debug(f"Auth0 client_id: {settings.AUTH0_ADVISER_WEB_CLIENT_ID}")
            logger.debug(f"Auth0 audience: {settings.AUTH0_AUDIENCE}")
            
            response = requests.post(
                f"{settings.AUTH0_ISSUER}/oauth/token",
                json={
                    "grant_type": "password",
                    "client_id": settings.AUTH0_ADVISER_WEB_CLIENT_ID,
                    "client_secret": settings.AUTH0_ADVISER_WEB_CLIENT_SECRET,
                    "username": email,
                    "password": password,
                    "audience": settings.AUTH0_AUDIENCE,
                    "scope": "offline_access"
                }
            )
            
            logger.debug(f"Auth0 response status: {response.status_code}")
            
            if response.status_code != 200:
                logger.error(f"Auth0 authentication failed for {email} with status {response.status_code}")
                logger.debug(f"Auth0 error response: {response.text}")
                
                if response.status_code == 403:
                    return Response({"error": "Invalid email or password"}, status=status.HTTP_401_UNAUTHORIZED)
                elif response.status_code == 401:
                    return Response({"error": "Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)
                elif response.status_code == 429:
                    return Response({"error": "Too many login attempts. Please try again later."}, status=status.HTTP_429_TOO_MANY_REQUESTS)
                else:
                    return Response({"error": "Authentication service unavailable"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
            
            logger.debug(f"Auth0 authentication successful for user: {email}")
            auth_data = response.json()
            logger.debug(f"Auth0 Response after login: {auth_data}")
            
            logger.info(f"Login successful for user: {email}")
            logger.debug(f"Returning user data: {db_user}")
            
            return Response({
                "message": "Login successful",
                "accessToken": auth_data.get("access_token"),
                "tokenType": auth_data.get("token_type"),
                "refreshToken": auth_data.get("refresh_token"),
                "expiresIn": auth_data.get("expires_in"),
                "user": db_user
            }, status=status.HTTP_200_OK)
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Login API call Adviser>Auth0 failed for user {email}, server says: {str(e)}")
            logger.debug(f"Request exception details: {e.__class__.__name__}: {str(e)}")
            
            if hasattr(e, 'response'):
                # Start at high-numbered error codes and move down
                if e.response and e.response.status_code >= 500:
                    return Response({"error": str(e)}, status=e.response.status_code)
                if e.response and e.response.status_code == 400:
                    return Response({"error": "Bad Request"}, status=status.HTTP_400_BAD_REQUEST)
                if e.response and e.response.status_code == 401:
                    return Response({"error": "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)
                if e.response and e.response.status_code == 403:
                    return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)
                if e.response and e.response.status_code >= 400:
                    return Response({"error": str(e)}, status=e.response.status_code)
                if e.response and e.response.status_code >= 300:
                    return Response({"error": str(e)}, status=e.response.status_code)
            
            return Response({"error": "Internal Server Error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            
        except Exception as e:
            logger.error(f"Unexpected error during login for user {email}: {str(e)}")
            logger.debug(f"Exception details: {e.__class__.__name__}: {str(e)}")
            return Response({"error": "Internal Server Error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _check_and_update_user_activation(self, email, user_id):
        """Check Auth0 email verification and update user status if verified."""
        try:
            from ..utils import auth_utils
            from ..models import User
            
            logger.debug(f"Getting Auth0 management token for email verification check")
            token = auth_utils.get_management_token()
            logger.debug(f"Fetching Auth0 user data for {email}")
            auth_user = auth_utils.get_user_by_email(email, token)
            
            email_verified = auth_user.get("email_verified")
            logger.info(f"Auth0 email_verified status for {email}: {email_verified}")
            
            if email_verified:
                logger.info(f"Email verified during login, updating user {email} status to ACTIVE")
                # Update user status in database
                user_obj = User.objects.get(id=user_id)
                user_obj.status = "ACTIVE"
                user_obj.save()
                logger.info(f"User {email} status updated to ACTIVE in database")
                return "ACTIVE"
            else:
                return "PENDING"
                
        except Exception as e:
            logger.error(f"Error checking Auth0 email verification for {email}: {str(e)}")
            logger.debug(f"Auth0 check exception details: {e.__class__.__name__}: {str(e)}")
            return "PENDING"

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
            
            logger.debug(f"Auth0 Response after refresh token: {auth_data}")
            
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
            
            logger.debug(f"Auth0 Response after revoking refresh token: {response.status_code}")
            
            return Response({
                "message": "Refresh token revoked",
            }, status=status.HTTP_200_OK)
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Revoke token API call failed: {str(e)}")
            return Response({"error": "Error revoking token"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
