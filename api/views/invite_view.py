import json
import requests
import secrets
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status, serializers
from rest_framework.exceptions import ValidationError, NotFound, PermissionDenied
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiResponse
from django.utils.decorators import method_decorator

from api.middlewares.check_activated_user import check_activated_user
from ..utils.logger import get_structured_logger
from ..models import User, Organization
from ..serializers.invite_serializer import InviteRequestSerializer, InviteResponseSerializer

logger = get_structured_logger()

class InviteView(APIView):
    """Endpoint to invite new users to the organization."""
    permission_classes = [IsAuthenticated]

    @extend_schema(
        description="Invite a new user to the current organization",
        request=InviteRequestSerializer,
        responses={
            200: InviteResponseSerializer,
            400: OpenApiResponse(description="Bad request"),
            403: OpenApiResponse(description="User is not an admin"),
            500: OpenApiResponse(description="Internal server error"),
        }
    )
    @method_decorator(check_activated_user)
    def post(self, request):
        """Handle the invite user request."""
        serializer = InviteRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({"error": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

        name = serializer.validated_data.get('name')
        email = serializer.validated_data.get('email')

        # Get the user ID from the authenticated request
        user_id = request.user.id

        try:
            # Get the user and organization using Django ORM
            try:
                user = User.objects.select_related('org').get(id=user_id)
            except User.DoesNotExist:
                return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)

            # Check if the user is an admin (admin_email matches user email)
            if user.email != user.org.admin_email:
                logger.error("User is not an admin of their organization", user_id=user_id, user_email=user.email, org_admin_email=user.org.admin_email, endpoint="/api/v1/invite", method="POST")
                return Response(
                    {"error": "Only organization admins can invite new users"},
                    status=status.HTTP_403_FORBIDDEN
                )

            # Check if the invited user already exists
            if User.objects.filter(email=email).exists():
                return Response(
                    {"error": "A user with this email address already exists"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Generate a random password for the new user
            pwd_letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
            pwd_punct = "!@#$%^*(),./?-_+"
            pwd_nums = "1234567890"
            random_password = ''.join(secrets.choice(pwd_letters) for _ in range(12)) + ''.join(secrets.choice(pwd_punct) for _ in range(2)) + ''.join(secrets.choice(pwd_nums) for _ in range(2))

            # Create a user in Auth0
            auth0_response = requests.post(
                f"{settings.AUTH0_ISSUER}/api/v2/users",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self._get_auth0_management_token()}"
                },
                json={
                    "email": email,
                    "name": name,
                    "connection": "Username-Password-Authentication",
                    "password": random_password,
                    "email_verified": True
                }
            )

            if auth0_response.status_code >= 400:
                logger.error("Auth0 user creation failed", user_id=user_id, invite_email=email, status_code=auth0_response.status_code, response_text=auth0_response.text, endpoint="/api/v1/invite", method="POST")
                return Response(
                    {"error": "Failed to create user in Auth0", "details": auth0_response.json()},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )

            auth0_user = auth0_response.json()
            new_user_id = auth0_user["user_id"]

            # Auto-verify email for integration test users
            adviser_env = settings.ADVISER_ENV.lower()
            adviser_phase = settings.ADVISER_PHASE.upper()

            if ("staging" in email.lower() and "adviser.sh" in email.lower() and
                adviser_env == "stage" and adviser_phase == "BETA"):
                logger.info("Auto-verifying email for integration test invited user", inviter_user_id=user_id, invite_email=email, endpoint="/api/v1/invite", method="POST")
                try:
                    self._verify_auth0_user_email(new_user_id)
                    logger.info("Email verified successfully for integration invited user", inviter_user_id=user_id, invite_email=email, endpoint="/api/v1/invite", method="POST")
                except Exception as e:
                    logger.warning("Failed to verify email for integration invited user, continuing invite process", inviter_user_id=user_id, invite_email=email, error=str(e), endpoint="/api/v1/invite", method="POST")

            # Send password reset email to the user
            reset_response = requests.post(
                f"{settings.AUTH0_ISSUER}/dbconnections/change_password",
                json={
                    "client_id": settings.AUTH0_CLIENT_ID,
                    "email": email,
                    "connection": "Username-Password-Authentication"
                }
            )

            if reset_response.status_code >= 400:
                logger.error("Password reset email failed", inviter_user_id=user_id, invite_email=email, status_code=reset_response.status_code, response_text=reset_response.text, endpoint="/api/v1/invite", method="POST")
                # Continue anyway as the user was created - we can handle this error differently if needed

            # Create user in the database using Django ORM
            User.objects.create(
                id=new_user_id,
                email=email,
                name=name,
                org=user.org,
                status="PENDING",
                roles=[]  # Set default empty roles array
            )

            # Return success response
            return Response({
                "message": "User invited successfully",
                "user": {
                    "id": new_user_id,
                    "email": email,
                    "name": name,
                    "organization": {
                        "id": user.org.id,
                        "name": user.org.name
                    },
                    "status": "PENDING"
                }
            }, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error("Error inviting user", inviter_user_id=user_id, invite_email=email, error=str(e), endpoint="/api/v1/invite", method="POST")
            return Response({"error": "Internal Server Error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _get_auth0_management_token(self):
        """Get Auth0 Management API token."""
        try:
            response = requests.post(
                f"{settings.AUTH0_ISSUER}/oauth/token",
                json={
                    "client_id": settings.AUTH0_MANAGEMENT_CLIENT_ID,
                    "client_secret": settings.AUTH0_MANAGEMENT_CLIENT_SECRET,
                    "audience": f"{settings.AUTH0_ISSUER}/api/v2/",
                    "grant_type": "client_credentials"
                }
            )

            if response.status_code >= 400:
                logger.error("Auth0 management token request failed", status_code=response.status_code, response_text=response.text, endpoint="/api/v1/invite", method="POST")
                raise Exception("Failed to get Auth0 management token")

            return response.json()["access_token"]
        except Exception as e:
            logger.error("Error getting Auth0 management token", error=str(e), endpoint="/api/v1/invite", method="POST")
            raise

    def _verify_auth0_user_email(self, user_id):
        """Mark Auth0 user email as verified."""
        try:
            token = self._get_auth0_management_token()

            response = requests.patch(
                f"{settings.AUTH0_ISSUER}/api/v2/users/{user_id}",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {token}"
                },
                json={
                    "email_verified": True
                }
            )

            if response.status_code >= 400:
                logger.error("Auth0 email verification failed", user_id=user_id, status_code=response.status_code, response_text=response.text, endpoint="/api/v1/invite", method="POST")
                raise Exception(f"Failed to verify Auth0 user email: {response.text}")

            logger.debug("Auth0 user email verified successfully", user_id=user_id, endpoint="/api/v1/invite", method="POST")
            return True

        except Exception as e:
            logger.error("Error verifying Auth0 user email", user_id=user_id, error=str(e), endpoint="/api/v1/invite", method="POST")
            raise
