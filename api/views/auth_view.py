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
from ..utils.logger import get_structured_logger
from ..utils.common_utils import strip_organization_prefix
from ..middlewares.check_activated_user import check_activated_user

logger = get_structured_logger()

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

        logger.info("Login attempt", user_email=email, endpoint="/login", method="POST")
        logger.debug("Login initiated with password received", user_email=email, endpoint="/login", method="POST")

        try:
            # Query the database to find user with the provided email using Django ORM
            from ..models import User

            try:
                user = User.objects.select_related('org').get(email=email)
            except User.DoesNotExist:
                logger.warning("User not found in database", user_email=email, endpoint="/login", method="POST")
                return Response({"error": "Not in Adviser Systems. Sign up first?"}, status=status.HTTP_404_NOT_FOUND)

            logger.debug("User found in database", user_email=email, user_status=user.status, endpoint="/login", method="POST")

            db_user = {
                "id": user.id,
                "email": user.email,
                "name": user.name,
                "status": user.status,
                "organization": {
                    "name": strip_organization_prefix(user.org.name),
                    "stripe_customer_id": user.org.stripe_customer_id
                }
            }

            # Check and update user activation status during login
            user_status = user.status
            logger.debug("User status check", user_email=email, user_status=user_status, status_type=type(user_status).__name__, endpoint="/login", method="POST")

            if user_status != "ACTIVE":
                if user_status is None or user_status == "":
                    logger.warning("User has null/empty status - signup may have failed to set status", user_email=email, endpoint="/login", method="POST")
                    return Response({"error": "Account status not set. Please contact support or try signing up again."}, status=status.HTTP_403_FORBIDDEN)
                elif user_status == "PENDING":
                    logger.info("User has PENDING status - checking Auth0 email verification", user_email=email, user_status="PENDING", endpoint="/login", method="POST")

                    # Check Auth0 email verification and update status if verified
                    updated_status = self._check_and_update_user_activation(email, user.id)
                    if updated_status == "ACTIVE":
                        # Note: db_user.status is read-only, status is updated in database via _check_and_update_user_activation
                        logger.info("User status updated to ACTIVE during login", user_email=email, user_status="ACTIVE", operation="status_update", endpoint="/login", method="POST")
                    else:
                        logger.warning("User email is not verified in Auth0", user_email=email, endpoint="/login", method="POST")
                        return Response({"error": "Check email for Activation Code before logging in."}, status=status.HTTP_403_FORBIDDEN)
                else:
                    logger.warning("User has unexpected status", user_email=email, user_status=user_status, endpoint="/login", method="POST")
                    return Response({"error": f"Account status is '{user_status}'. Please contact support."}, status=status.HTTP_403_FORBIDDEN)

            # Call Auth0 API to authenticate the user and get tokens
            logger.debug("Calling Auth0 authentication", user_email=email, endpoint="/login", method="POST")
            logger.debug("Auth0 configuration", auth0_issuer=settings.AUTH0_ISSUER, auth0_client_id=settings.AUTH0_ADVISER_WEB_CLIENT_ID, auth0_audience=settings.AUTH0_AUDIENCE, endpoint="/login", method="POST")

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

            logger.debug("Auth0 response received", auth0_status_code=response.status_code, endpoint="/login", method="POST")

            if response.status_code != 200:
                logger.error("Auth0 authentication failed", user_email=email, auth0_status_code=response.status_code, endpoint="/login", method="POST")
                logger.debug("Auth0 error response", auth0_error_response=response.text, endpoint="/login", method="POST")

                if response.status_code == 403:
                    return Response({"error": "Invalid email or password"}, status=status.HTTP_401_UNAUTHORIZED)
                elif response.status_code == 401:
                    return Response({"error": "Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)
                elif response.status_code == 429:
                    return Response({"error": "Too many login attempts. Please try again later."}, status=status.HTTP_429_TOO_MANY_REQUESTS)
                else:
                    return Response({"error": "Authentication service unavailable"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

            logger.debug("Auth0 authentication successful", user_email=email, endpoint="/login", method="POST")
            auth_data = response.json()
            logger.debug("Auth0 response after login", auth0_response=auth_data, endpoint="/login", method="POST")

            logger.info("Login successful", user_email=email, endpoint="/login", method="POST")
            logger.debug("Returning user data", user_data=db_user, endpoint="/login", method="POST")

            return Response({
                "message": "Login successful",
                "accessToken": auth_data.get("access_token"),
                "tokenType": auth_data.get("token_type"),
                "refreshToken": auth_data.get("refresh_token"),
                "expiresIn": auth_data.get("expires_in"),
                "user": db_user
            }, status=status.HTTP_200_OK)

        except requests.exceptions.RequestException as e:
            logger.error("Login API call Adviser>Auth0 failed", user_email=email, error_message=str(e), endpoint="/login", method="POST")
            logger.debug("Request exception details", exception_type=e.__class__.__name__, exception_message=str(e), endpoint="/login", method="POST")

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
            logger.error("Unexpected error during login", user_email=email, error_message=str(e), endpoint="/login", method="POST")
            logger.debug("Exception details", exception_type=e.__class__.__name__, exception_message=str(e), endpoint="/login", method="POST")
            return Response({"error": "Internal Server Error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _check_and_update_user_activation(self, email, user_id):
        """Check Auth0 email verification and update user status if verified."""
        try:
            from ..utils import auth_utils
            from ..models import User

            logger.debug("Getting Auth0 management token for email verification check", user_email=email, endpoint="/login", method="POST")
            token = auth_utils.get_management_token()
            logger.debug("Fetching Auth0 user data", user_email=email, endpoint="/login", method="POST")
            auth_user = auth_utils.get_user_by_email(email, token)

            email_verified = auth_user.get("email_verified")
            logger.info("Auth0 email_verified status", user_email=email, email_verified=email_verified, endpoint="/login", method="POST")

            if email_verified:
                logger.info("Email verified during login, updating user status to ACTIVE", user_email=email, endpoint="/login", method="POST")
                # Update only the status field to avoid null constraint issues with other fields
                User.objects.filter(id=user_id).update(status="ACTIVE")
                logger.info("User status updated to ACTIVE in database", user_email=email, user_status="ACTIVE", endpoint="/login", method="POST")
                return "ACTIVE"
            else:
                return "PENDING"

        except Exception as e:
            logger.error("Error checking Auth0 email verification", user_email=email, error_message=str(e), endpoint="/login", method="POST")
            logger.debug("Auth0 check exception details", exception_type=e.__class__.__name__, exception_message=str(e), endpoint="/login", method="POST")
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

            logger.debug("Auth0 response after refresh token", auth0_response=auth_data, endpoint="/refresh", method="POST")

            return Response({
                "message": "Refresh token successful",
                "accessToken": auth_data.get("access_token"),
                "refreshToken": auth_data.get("refresh_token"),
            }, status=status.HTTP_200_OK)

        except requests.exceptions.RequestException as e:
            logger.error("Refresh token API call failed", error_message=str(e), endpoint="/refresh", method="POST")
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

            logger.debug("Auth0 response after revoking refresh token", auth0_status_code=response.status_code, endpoint="/revoke", method="POST")

            return Response({
                "message": "Refresh token revoked",
            }, status=status.HTTP_200_OK)

        except requests.exceptions.RequestException as e:
            logger.error("Revoke token API call failed", error_message=str(e), endpoint="/revoke", method="POST")
            return Response({"error": "Error revoking token"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
