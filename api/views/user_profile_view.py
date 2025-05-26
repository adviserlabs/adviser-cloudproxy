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
from ..utils.logger import LoggerSingleton
from ..utils.db_utils import DatabaseConnection
from ..middlewares.check_activated_user import check_activated_user
from django.utils.decorators import method_decorator

logger = LoggerSingleton.get_logger()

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
            # Fetch user from database
            query = """
            SELECT u.id, u.email, u.name, u.status, u.org_id,
                   o.name as org_name, o.stripe_customer_id, o.admin_email
            FROM user u
            JOIN organization o ON u.org_id = o.id
            WHERE u.id = %s
            """
            
            user_data = DatabaseConnection.execute_query(query, (user_id,), fetch_one=True)
            
            if not user_data:
                return Response({"error": "User not found"}, status=status.HTTP_400_BAD_REQUEST)
            
            # Format the response
            user = {
                "id": user_data["id"],
                "email": user_data["email"],
                "name": user_data["name"],
                "organization": {
                    "name": user_data["org_name"],
                    "stripe_customer_id": user_data["stripe_customer_id"],
                    "admin_email": user_data["admin_email"]
                },
                "status": user_data["status"]
            }
            
            return Response(user, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Error fetching user profile: {str(e)}")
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
                logger.error(f"URL pattern collision: Request for /api/v1/users/clusters/ was incorrectly routed to UserProfileByIdView")
                return Response({"error": "URL pattern collision: This endpoint does not handle /clusters/ requests"}, 
                               status=status.HTTP_404_NOT_FOUND)
                               
            logger.debug(f"Retrieving UserProfileByIdView user_id={user_id}")
            
            query_curr_user = """
            SELECT org_id FROM user WHERE id = %s
            """
            curr_user_data = DatabaseConnection.execute_query(query_curr_user, (curr_user_id,), fetch_one=True)
            
            if not curr_user_data:
                return Response({"error": "Current user not found"}, status=status.HTTP_400_BAD_REQUEST)
            
            org_id = curr_user_data["org_id"]
            
            # Get the requested user within the same organization
            query = """
            SELECT u.id, u.email, u.name, u.status, u.org_id,
                   o.name as org_name, o.stripe_customer_id, o.admin_email
            FROM user u
            JOIN organization o ON u.org_id = o.id
            WHERE u.id = %s AND u.org_id = %s
            """
            
            user_data = DatabaseConnection.execute_query(query, (user_id, org_id), fetch_one=True)
            
            if not user_data:
                return Response(
                    {"error": "User not found. If you know the user exists, they may be in a different Organization."}, 
                    status=status.HTTP_404_NOT_FOUND
                )
            
            # Format the response
            user = {
                "id": user_data["id"],
                "email": user_data["email"],
                "name": user_data["name"],
                "organization": {
                    "name": user_data["org_name"],
                    "stripe_customer_id": user_data["stripe_customer_id"],
                    "admin_email": user_data["admin_email"]
                },
                "status": user_data["status"]
            }
            
            return Response(user, status=status.HTTP_200_OK)
                
        except Exception as e:
            logger.error(f"Error fetching user profile by ID: {str(e)}")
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
            # Get current user's organization
            curr_user_id = request.user.id
            
            query_curr_user = """
            SELECT org_id FROM user WHERE id = %s
            """
            curr_user_data = DatabaseConnection.execute_query(query_curr_user, (curr_user_id,), fetch_one=True)
            
            if not curr_user_data:
                return Response({"error": "Current user not found"}, status=status.HTTP_400_BAD_REQUEST)
            
            org_id = curr_user_data["org_id"]
            
            # Get all users in the organization
            query = """
            SELECT u.id, u.email, u.name, u.status, u.org_id,
                   o.name as org_name, o.stripe_customer_id, o.admin_email
            FROM user u
            JOIN organization o ON u.org_id = o.id
            WHERE u.org_id = %s
            """
            
            users_data = DatabaseConnection.execute_query(query, (org_id,), fetch_all=True)
            
            if not users_data:
                return Response({"error": "No users found"}, status=status.HTTP_400_BAD_REQUEST)
            
            # Format the response
            users = [
                {
                    "id": user["id"],
                    "email": user["email"],
                    "name": user["name"],
                    "organization": {
                        "name": user["org_name"],
                        "stripe_customer_id": user["stripe_customer_id"],
                        "admin_email": user["admin_email"]
                    },
                    "status": user["status"]
                }
                for user in users_data
            ]
            
            return Response(users, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Error fetching users: {str(e)}")
            return Response({"error": "Internal Server Error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
