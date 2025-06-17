import json
import requests
import secrets
import string
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status, serializers
from rest_framework.exceptions import ValidationError, NotFound, PermissionDenied
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiResponse
from django.utils.decorators import method_decorator

from api.middlewares.check_activated_user import check_activated_user
from ..utils.logger import LoggerSingleton
from ..utils.db_utils import DatabaseConnection
from ..serializers.invite_serializer import InviteRequestSerializer, InviteResponseSerializer

logger = LoggerSingleton.get_logger()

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
            # Check if the user is an admin of the organization
            query = """
            SELECT u.id, u.email, u.name, o.id as org_id, o.name as org_name, o.admin_email
            FROM user u
            JOIN organization o ON u.org_id = o.id
            WHERE u.id = %s
            """
            
            user_data = DatabaseConnection.execute_query(query, (user_id,), fetch_one=True)
            
            if not user_data:
                return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)
            
            # Check if the user is an admin (admin_email matches user email)
            if user_data["email"] != user_data["admin_email"]:
                logger.error(f"User {user_id} is not an admin of their organization")
                return Response(
                    {"error": "Only organization admins can invite new users"}, 
                    status=status.HTTP_403_FORBIDDEN
                )
            
            # Check if the invited user already exists
            check_query = """
            SELECT id FROM user WHERE email = %s
            """
            existing_user = DatabaseConnection.execute_query(check_query, (email,), fetch_one=True)
            
            if existing_user:
                return Response(
                    {"error": "A user with this email address already exists"}, 
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Generate a random password for the new user
            password_chars = string.ascii_letters + string.digits + string.punctuation
            random_password = ''.join(secrets.choice(password_chars) for _ in range(16))
            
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
                    "email_verified": False
                }
            )
            
            if auth0_response.status_code >= 400:
                logger.error(f"Auth0 user creation failed: {auth0_response.status_code} - {auth0_response.text}")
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
                logger.info(f"Auto-verifying email for integration test invited user: {email}")
                try:
                    self._verify_auth0_user_email(new_user_id)
                    logger.info(f"Email verified successfully for integration invited user: {email}")
                except Exception as e:
                    logger.warning(f"Failed to verify email for integration invited user {email}: {str(e)}, continuing invite process")
            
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
                logger.error(f"Password reset email failed: {reset_response.status_code} - {reset_response.text}")
                # Continue anyway as the user was created - we can handle this error differently if needed
            
            # Create user in the database
            org_id = user_data["org_id"]
            
            # Insert the new user into the database
            insert_query = """
            INSERT INTO user (id, email, name, org_id, status)
            VALUES (%s, %s, %s, %s, %s)
            """
            
            DatabaseConnection.execute_query(
                insert_query, 
                (new_user_id, email, name, org_id, "PENDING")
            )
            
            # Return success response
            return Response({
                "message": "User invited successfully",
                "user": {
                    "id": new_user_id,
                    "email": email,
                    "name": name,
                    "organization": {
                        "id": org_id,
                        "name": user_data["org_name"]
                    },
                    "status": "PENDING"
                }
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Error inviting user: {str(e)}")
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
                logger.error(f"Auth0 management token request failed: {response.status_code} - {response.text}")
                raise Exception("Failed to get Auth0 management token")
                
            return response.json()["access_token"]
        except Exception as e:
            logger.error(f"Error getting Auth0 management token: {str(e)}")
            raise
            
    def _verify_auth0_user_email(self, user_id):
        """Mark Auth0 user email as verified."""
        try:
            token = self._get_auth0_management_token()
            
            response = requests.patch(
                f"{settings.AUTH0_ISSUER.rstrip('/')}/api/v2/users/{user_id}",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {token}"
                },
                json={
                    "email_verified": True
                }
            )
            
            if response.status_code >= 400:
                logger.error(f"Auth0 email verification failed: {response.status_code} - {response.text}")
                raise Exception(f"Failed to verify Auth0 user email: {response.text}")
                
            logger.debug(f"Auth0 user email verified successfully for user: {user_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error verifying Auth0 user email: {str(e)}")
            raise
