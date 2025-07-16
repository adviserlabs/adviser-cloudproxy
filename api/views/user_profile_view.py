import json
import os
from django.conf import settings
from ray import method
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status, serializers
from rest_framework.exceptions import ValidationError, NotFound
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiResponse
from ..utils.logger import get_structured_logger
from ..models import User, Organization
from ..utils.common_utils import strip_organization_prefix
from ..middlewares.check_activated_user import check_activated_user
from django.utils.decorators import method_decorator

logger = get_structured_logger()

class ProfileUserOrganizationSerializer(serializers.Serializer):
    name = serializers.CharField()
    stripe_customer_id = serializers.CharField(required=False, allow_null=True)
    admin_email = serializers.EmailField(required=False, allow_null=True)

class UserProfileSerializer(serializers.Serializer):
    id = serializers.CharField()
    email = serializers.EmailField()
    name = serializers.CharField()
    organization = ProfileUserOrganizationSerializer()
    status = serializers.CharField(required=False, allow_null=True)

class UserProfileView(APIView):
    """Get the current user's profile information."""
    permission_classes = [IsAuthenticated]

    @extend_schema(
        description="Get the current user's profile information",
        responses={
            200: UserProfileSerializer,
            400: OpenApiResponse(description="Bad request"),
            500: OpenApiResponse(description="Internal server error"),
        }
    )
    def get(self, request):
        user_id = request.user.id

        try:
            # Fetch user from database using Django ORM
            try:
                user_obj = User.objects.select_related('org').get(id=user_id)
            except User.DoesNotExist:
                return Response({"error": "User not found"}, status=status.HTTP_400_BAD_REQUEST)

            # Format the response
            user = {
                "id": user_obj.id,
                "email": user_obj.email,
                "name": user_obj.name,
                "organization": {
                    "name": strip_organization_prefix(user_obj.org.name),
                    "stripe_customer_id": user_obj.org.stripe_customer_id,
                    "admin_email": user_obj.org.admin_email
                },
                "status": user_obj.status
            }

            return Response(user, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error("Error fetching user profile", user_id=user_id, error=str(e), endpoint="/api/v1/users/profile", method="GET")
            return Response({"error": "Internal Server Error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class UserProfileByIdView(APIView):
    """Get a user profile by ID within the current organization."""
    permission_classes = [IsAuthenticated]

    @extend_schema(
        description="Get profile of a specific user in the current organization",
        parameters=[
            OpenApiParameter(name="user_id", location=OpenApiParameter.PATH, required=True, type=str)
        ],
        responses={
            200: UserProfileSerializer,
            404: OpenApiResponse(description="User not found"),
            500: OpenApiResponse(description="Internal server error"),
        }
    )
    @method_decorator(check_activated_user)
    def get(self, request, user_id):
        try:
            # Get current user's organization
            curr_user_id = request.user.id
            if user_id == 'clusters':
                logger.error("URL pattern collision: Request for /api/v1/users/clusters/ was incorrectly routed to UserProfileByIdView", user_id=user_id, endpoint="/api/v1/users/{user_id}", method="GET")
                return Response({"error": "URL pattern collision: This endpoint does not handle /clusters/ requests"},
                               status=status.HTTP_404_NOT_FOUND)

            logger.debug("Retrieving user profile by ID", user_id=user_id, endpoint="/api/v1/users/{user_id}", method="GET")

            # Get current user's organization using Django ORM
            try:
                curr_user = User.objects.get(id=curr_user_id)
            except User.DoesNotExist:
                return Response({"error": "Current user not found"}, status=status.HTTP_400_BAD_REQUEST)

            org_id = curr_user.org_id

            # Get the requested user within the same organization using Django ORM
            try:
                user_obj = User.objects.select_related('org').get(id=user_id, org_id=org_id)
            except User.DoesNotExist:
                return Response(
                    {"error": "User not found. If you know the user exists, they may be in a different Organization."},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Format the response
            user = {
                "id": user_obj.id,
                "email": user_obj.email,
                "name": user_obj.name,
                "organization": {
                    "name": strip_organization_prefix(user_obj.org.name),
                    "stripe_customer_id": user_obj.org.stripe_customer_id,
                    "admin_email": user_obj.org.admin_email
                },
                "status": user_obj.status
            }

            return Response(user, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error("Error fetching user profile by ID", user_id=user_id, error=str(e), endpoint="/api/v1/users/{user_id}", method="GET")
            return Response({"error": "Internal Server Error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class GetUsersView(APIView):
    """Get all users in the current organization."""
    permission_classes = [IsAuthenticated]

    @extend_schema(
        description="Get all users in the current organization",
        responses={
            200: UserProfileSerializer(many=True),
            400: OpenApiResponse(description="No users found"),
            500: OpenApiResponse(description="Internal server error"),
        }
    )
    @method_decorator(check_activated_user)
    def get(self, request):
        try:
            # Get current user's organization using Django ORM
            curr_user_id = request.user.id

            try:
                curr_user = User.objects.get(id=curr_user_id)
            except User.DoesNotExist:
                return Response({"error": "Current user not found"}, status=status.HTTP_400_BAD_REQUEST)

            org_id = curr_user.org_id

            # Get all users in the organization using Django ORM
            users_qs = User.objects.select_related('org').filter(org_id=org_id)

            if not users_qs.exists():
                return Response({"error": "No users found"}, status=status.HTTP_400_BAD_REQUEST)

            # Format the response
            users = [
                {
                    "id": user.id,
                    "email": user.email,
                    "name": user.name,
                    "organization": {
                        "name": strip_organization_prefix(user.org.name),
                        "stripe_customer_id": user.org.stripe_customer_id,
                        "admin_email": user.org.admin_email
                    },
                    "status": user.status
                }
                for user in users_qs
            ]

            return Response(users, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error("Error fetching users", current_user_id=curr_user_id, error=str(e), endpoint="/api/v1/users", method="GET")
            return Response({"error": "Internal Server Error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
