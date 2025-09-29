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
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        user_id = request.user.id

        try:
            # Fetch user from database using Django ORM
            try:
                user = User.objects.select_related('org').get(id=user_id)
                logger.context(org_id=user.org.id, user_id=user_id)
            except User.DoesNotExist:
                logger.error("User not found", user_id=user_id)
                return Response({"error": "User not found"}, status=status.HTTP_400_BAD_REQUEST)

            # Format the response
            user = {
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

            return Response(user, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error("Error fetching user profile", error=str(e))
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
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        try:
            # Get current user's organization
            user_id = request.user.id
            if user_id == 'clusters':
                logger.error("URL pattern collision: Request for /api/v1/users/clusters/ was incorrectly routed to UserProfileByIdView", user_id=user_id)
                return Response({"error": "URL pattern collision: This endpoint does not handle /clusters/ requests"},
                               status=status.HTTP_404_NOT_FOUND)

            logger.debug("Retrieving user profile by ID", user_id=user_id)

            # Get the requested user within the same organization using Django ORM
            try:
                user = User.objects.select_related('org').get(id=user_id)
                logger.context(org_id=user.org.id, user_id=user_id)
            except User.DoesNotExist:
                return Response(
                    {"error": "User not found. If you know the user exists, they may be in a different organization."},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Format the response
            user = {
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

            return Response(user, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error("Error fetching user profile by ID", error=str(e))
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
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        try:
            # Get current user's organization using Django ORM
            user_id = request.user.id

            try:
                user = User.objects.get(id=user_id)
            except User.DoesNotExist:
                return Response({"error": "Current user not found"}, status=status.HTTP_400_BAD_REQUEST)

            org_id = user.org_id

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
            logger.error("Error fetching users", user_id=user_id, error=str(e))
            return Response({"error": "Internal Server Error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
