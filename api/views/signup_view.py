import json
import os
import re
import stripe
import requests
import secrets
import string
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework import status, serializers
from rest_framework.exceptions import ValidationError
from drf_spectacular.utils import extend_schema, OpenApiResponse
from ..utils.logger import LoggerSingleton
from ..utils.db_utils import DatabaseConnection
from ..utils.aws_utils import aws_account_manager
from ..utils.azure_utils import azure_subscription_manager
from ..serializers.signup_serializer import (
    SignupRequestSerializer, 
    SignupResponseSerializer
)

logger = LoggerSingleton.get_logger()

class SignupView(APIView):
    """Endpoint to handle user signup."""
    permission_classes = [AllowAny]
    
    @extend_schema(
        description="Sign up a new user with organization",
        request=SignupRequestSerializer,
        responses={
            200: SignupResponseSerializer,
            400: OpenApiResponse(description="Bad request"),
            409: OpenApiResponse(description="User or organization already exists"),
            500: OpenApiResponse(description="Internal server error"),
        }
    )
    def post(self, request):
        """Handle the user signup request."""
        serializer = SignupRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({"error": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
            
        user_name = serializer.validated_data.get('name')
        user_email = serializer.validated_data.get('email')
        user_password = serializer.validated_data.get('password')
        user_organization_name = serializer.validated_data.get('organization')

        # Set prefix based on environment
        adviser_env = os.environ.get("ADVISER_ENV", "").lower()
        if adviser_env in ["development", "dev"]:
            org_prefix = "dev-"
        if adviser_env in ["staging", "stage"]:
            org_prefix = "stg-"
        elif adviser_env in ["production", "prod"]:
            org_prefix = "prd-"
        else:
            org_prefix = "unk-"
        
        # Create org_name with prefix if not already there
        if not user_organization_name.startswith(org_prefix):
            prefixed_org_name = f"{org_prefix}{user_organization_name}"
        else:
            prefixed_org_name = user_organization_name
            
        try:
            # 1. Check if user already exists in Stripe
            try:
                stripe.api_key = settings.STRIPE_SECRET_KEY
                stripe_customers = stripe.Customer.list(email=user_email)
                if stripe_customers.data:
                    return Response(
                        {"error": "User with this email already exists in payment system"}, 
                        status=status.HTTP_409_CONFLICT
                    )
            except stripe.error.StripeError as e:
                logger.error(f"Stripe error checking existing customer: {str(e)}")
                # Continue anyway, we'll handle Stripe creation later
            
            # 2. Check if user exists in database
            check_user_query = """
            SELECT id FROM user WHERE email = %s
            """
            existing_user = DatabaseConnection.execute_query(check_user_query, (user_email,), fetch_one=True)
            
            if existing_user:
                return Response(
                    {"error": "User with this email already exists"}, 
                    status=status.HTTP_409_CONFLICT
                )
            
            # 3. Check if organization exists
            check_org_query = """
            SELECT id FROM organization WHERE name = %s
            """
            existing_org = DatabaseConnection.execute_query(check_org_query, (prefixed_org_name,), fetch_one=True)
            
            if existing_org:
                return Response(
                    {"error": "Organization with this name already exists"}, 
                    status=status.HTTP_409_CONFLICT
                )
            
            # 4. Create user in Auth0+Stripe
            logger.info(f"Creating Auth0 user for email: {user_email}")
            auth0_user_id = self._create_auth0_user(user_name, user_email, user_password)
            logger.debug(f"Auth0 user created with ID: {auth0_user_id}")
            
            logger.info(f"Creating Stripe customer for user: {user_email}")
            stripe_customer = self._create_stripe_customer(user_name, user_email, auth0_user_id)
            logger.debug(f"Stripe customer created with ID: {stripe_customer.id}")
            
            # 6. Update Auth0 user with Stripe customer ID
            self._update_auth0_user_metadata(auth0_user_id, stripe_customer.id)
            
            # Handle AWS account creation based on environment variables
            aws_cust_acct = os.environ.get("AWS_CUST_ACCT")
            aws_cust_req_id = os.environ.get("AWS_CUST_REQ_ID")
            
            if aws_cust_acct is None:
                logger.error("AWS_CUST_ACCT environment variable is not set")
                return Response(
                    {"error": "AWS_CUST_ACCT environment variable is required but not assigned"}, 
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
            if aws_cust_req_id is None:
                logger.error("AWS_CUST_REQ_ID environment variable is not set")
                return Response(
                    {"error": "AWS_CUST_REQ_ID environment variable is required but not assigned"}, 
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            
            if aws_cust_acct.lower() == "dynamic" and aws_cust_req_id.lower() == "dynamic":
                # Create AWS account dynamically (existing logic)
                auth0_id_stripped = auth0_user_id.replace('|', '')
                aws_account_email = f"customer+{auth0_id_stripped}@adviser.sh"
                aws_role_name = "OrganizationAccountAccessRole"
                
                aws_result = aws_account_manager.create_account(
                    email=aws_account_email,
                    account_name=prefixed_org_name,
                    role_name=aws_role_name
                )
                aws_account_id = aws_result["account_id"]
                aws_account_req_id = aws_result["aws_account_req_id"]
                logger.info(f"Created AWS account: {aws_account_id} for org: {prefixed_org_name}")
                logger.debug(f"AWS account request ID: {aws_account_req_id}")
            elif aws_cust_acct.lower() == "dynamic" or aws_cust_req_id.lower() == "dynamic":
                # Both variables must be "dynamic" or both must be static
                logger.error("AWS_CUST_ACCT and AWS_CUST_REQ_ID must both be 'dynamic' or both be static values")
                return Response(
                    {"error": "AWS_CUST_ACCT and AWS_CUST_REQ_ID must both be 'dynamic' or both be static values"}, 
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            else:
                # Use static AWS account values from environment variables
                aws_account_id = aws_cust_acct.strip()
                aws_account_req_id = aws_cust_req_id.strip()
                logger.info(f"Using static AWS account: {aws_account_id} for org: {prefixed_org_name}")
                logger.info(f"Using static AWS request ID: {aws_account_req_id} for org: {prefixed_org_name}")
                
                if not aws_account_id:
                    logger.error("AWS_CUST_ACCT environment variable is blank")
                    return Response(
                        {"error": "AWS_CUST_ACCT environment variable cannot be blank"}, 
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR
                    )
                
                if not aws_account_req_id:
                    logger.error("AWS_CUST_REQ_ID environment variable is blank")
                    return Response(
                        {"error": "AWS_CUST_REQ_ID environment variable cannot be blank"}, 
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR
                    )
            
            # Handle Azure subscription creation based on environment variables
            azure_cust_sub = os.environ.get("AZURE_CUST_SUB")
            azure_cust_client_secret = os.environ.get("AZURE_CUST_CLIENT_SECRET")
            azure_cust_role_assignment_id = os.environ.get("AZURE_CUST_ROLE_ASSIGNMENT_ID")
            azure_cust_service_principal_id = os.environ.get("AZURE_CUST_SERVICE_PRINCIPAL_ID")
            azure_cust_application_id = os.environ.get("AZURE_CUST_APPLICATION_ID")
            
            # Check all Azure environment variables are defined
            azure_env_vars = {
                "AZURE_CUST_SUB": azure_cust_sub,
                "AZURE_CUST_CLIENT_SECRET": azure_cust_client_secret,
                "AZURE_CUST_ROLE_ASSIGNMENT_ID": azure_cust_role_assignment_id,
                "AZURE_CUST_SERVICE_PRINCIPAL_ID": azure_cust_service_principal_id,
                "AZURE_CUST_APPLICATION_ID": azure_cust_application_id
            }
            
            for var_name, var_value in azure_env_vars.items():
                if var_value is None:
                    logger.error(f"{var_name} environment variable is not set")
                    return Response(
                        {"error": f"{var_name} environment variable is required but not assigned"}, 
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR
                    )
            
            # Check if all Azure variables are "dynamic" or all are static
            azure_dynamic_flags = [var.lower() == "dynamic" for var in azure_env_vars.values()]
            
            if all(azure_dynamic_flags):
                # Create Azure subscription and application dynamically (existing logic)
                azure_subscription_result = azure_subscription_manager.create_subscription(
                    organization_name=prefixed_org_name,
                    email=user_email
                )
                azure_subscription_id = azure_subscription_result["subscription_id"]
                logger.info(f"Created Azure subscription: {azure_subscription_id} for org: {prefixed_org_name}")
                logger.debug(f"Azure subscription details: {azure_subscription_result}")
                
                # Create Azure application for the subscription
                azure_app_result = azure_subscription_manager.create_azure_application(
                    org_name=prefixed_org_name,
                    subscription_id=azure_subscription_id
                )
                azure_application_id = azure_app_result["azure_application_id"]
                azure_service_principal_id = azure_app_result["azure_service_principal_id"]
                azure_client_secret = azure_app_result["azure_client_secret"]
                azure_role_assignment_id = azure_app_result["azure_role_assignment_id"]
                azure_subscription_req_id = None  # Not used in current implementation
                
                logger.info(f"Created Azure application: {azure_application_id} for org: {prefixed_org_name}")
            elif any(azure_dynamic_flags):
                # Mixed dynamic/static values are not allowed
                logger.error("All Azure environment variables must be 'dynamic' or all must be static values")
                return Response(
                    {"error": "All Azure environment variables must be 'dynamic' or all must be static values"}, 
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            else:
                # Use static Azure values from environment variables
                azure_subscription_id = azure_cust_sub.strip()
                azure_client_secret = azure_cust_client_secret.strip()
                azure_role_assignment_id = azure_cust_role_assignment_id.strip()
                azure_service_principal_id = azure_cust_service_principal_id.strip()
                azure_application_id = azure_cust_application_id.strip()
                azure_subscription_req_id = None  # This field is not used
                
                logger.info(f"Using static Azure subscription: {azure_subscription_id} for org: {prefixed_org_name}")
                logger.info(f"Using static Azure client secret: {azure_client_secret[:10]}... for org: {prefixed_org_name}")
                logger.info(f"Using static Azure role assignment ID: {azure_role_assignment_id} for org: {prefixed_org_name}")
                logger.info(f"Using static Azure service principal ID: {azure_service_principal_id} for org: {prefixed_org_name}")
                logger.info(f"Using static Azure application ID: {azure_application_id} for org: {prefixed_org_name}")
                
                # Check all static values are non-blank
                static_azure_vars = {
                    "AZURE_CUST_SUB": azure_subscription_id,
                    "AZURE_CUST_CLIENT_SECRET": azure_client_secret,
                    "AZURE_CUST_ROLE_ASSIGNMENT_ID": azure_role_assignment_id,
                    "AZURE_CUST_SERVICE_PRINCIPAL_ID": azure_service_principal_id,
                    "AZURE_CUST_APPLICATION_ID": azure_application_id
                }
                
                for var_name, var_value in static_azure_vars.items():
                    if not var_value:
                        logger.error(f"{var_name} environment variable is blank")
                        return Response(
                            {"error": f"{var_name} environment variable cannot be blank"}, 
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR
                        )
            
            # 7. Create organization in database
            org_status = "PENDING"  # Default status for new organizations
            logger.debug(f"Creating organization with status: {org_status}")
            
            insert_org_query = """
            INSERT INTO organization (
                name, admin_email, stripe_customer_id, 
                aws_account_id, aws_account_req_id,
                azure_subscription_id, azure_application_id, azure_client_secret,
                azure_role_assignment_id, azure_service_principal_id, azure_subscription_req_id,
                status
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            org_result = DatabaseConnection.execute_query(
                insert_org_query, 
                (
                    prefixed_org_name, user_email, stripe_customer.id, 
                    aws_account_id, aws_account_req_id,
                    azure_subscription_id, azure_application_id, azure_client_secret,
                    azure_role_assignment_id, azure_service_principal_id, azure_subscription_req_id,
                    org_status
                )
            )
            logger.debug(f"Organization created with result: {org_result}")
            
            org_id = org_result["affected_rows"]
            
            # Get the created organization ID
            get_org_query = """
            SELECT id FROM organization WHERE name = %s
            """
            org = DatabaseConnection.execute_query(get_org_query, (prefixed_org_name,), fetch_one=True)
            
            # 8. Create user in database
            # Check if email contains "integration" and "adviser.sh" for auto-activation
            # Only allow auto-activation in non-production environments
            user_status = "PENDING"
            adviser_env = os.environ.get("ADVISER_ENV", "").lower()
            phase = os.environ.get("PHASE", "").upper()
            
            if ("integration" in user_email.lower() and "adviser.sh" in user_email.lower() and adviser_env == "stage" and phase == "BETA"):
                user_status = "ACTIVE"
                logger.info(f"Auto-activating integration user: {user_email} (env: {adviser_env}, phase: {phase})")
                logger.debug(f"User status set to: {user_status}")
            elif "integration" in user_email.lower() and "adviser.sh" in user_email.lower():
                logger.warning(f"Integration email detected but not auto-activating due to environment: {user_email} (env: {adviser_env}, phase: {phase})")
            
            logger.debug(f"User will be created with status: {user_status}")
            
            insert_user_query = """
            INSERT INTO user (
                id, email, name, org_id, roles, status
            ) VALUES (%s, %s, %s, %s, %s, %s)
            """
            user_insert_result = DatabaseConnection.execute_query(
                insert_user_query, 
                (
                    auth0_user_id, user_email, user_name, org["id"], '{}', user_status
                )
            )
            logger.debug(f"User created in database with result: {user_insert_result}")
            logger.debug(f"User {user_email} created with status: {user_status} in org: {prefixed_org_name}")
            
            # 9. Assign beta-user role if in beta
            is_beta = os.environ.get("BETA", "false").lower() == "true"
            if is_beta:
                self._assign_auth0_role(auth0_user_id, "Beta-User")
            
            # 10. Return the created user
            user_data = {
                "id": auth0_user_id,
                "email": user_email,
                "name": user_name,
                "status": user_status,
                "organization": {
                    "name": prefixed_org_name,
                    "stripe_customer_id": stripe_customer.id,
                    "admin_email": user_email
                }
            }
            
            return Response({
                "message": "User created successfully",
                "user": user_data
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Error creating user: {str(e)}")
            logger.error(f"User email: {user_email}, Org name: {user_organization_name}")
            logger.debug(f"Full exception details: {e.__class__.__name__}: {str(e)}")
            return Response({"error": f"Internal Server Error: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def _get_auth0_management_token(self):
        """Get Auth0 Management API token."""
        try:
            response = requests.post(
                f"{settings.AUTH0_ISSUER.rstrip('/')}/oauth/token",
                json={
                    "client_id": settings.AUTH0_MANAGEMENT_CLIENT_ID,
                    "client_secret": settings.AUTH0_MANAGEMENT_CLIENT_SECRET,
                    "audience": f"{settings.AUTH0_ISSUER.rstrip('/')}/api/v2/",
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
            
    def _create_auth0_user(self, name, email, password):
        """Create user in Auth0."""
        try:
            token = self._get_auth0_management_token()
            
            response = requests.post(
                f"{settings.AUTH0_ISSUER.rstrip('/')}/api/v2/users",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {token}"
                },
                json={
                    "email": email,
                    "name": name,
                    "password": password,
                    "connection": "Username-Password-Authentication",
                    "email_verified": False
                }
            )
            
            if response.status_code >= 400:
                logger.error(f"Auth0 user creation failed: {response.status_code} - {response.text}")
                raise Exception(f"Failed to create user in Auth0: {response.text}")
                
            return response.json()["user_id"]
            
        except Exception as e:
            logger.error(f"Error creating Auth0 user: {str(e)}")
            raise
            
    def _create_stripe_customer(self, name, email, auth0_user_id):
        """Create customer in Stripe."""
        try:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            
            customer = stripe.Customer.create(
                email=email,
                name=name,
                metadata={
                    "auth0_user_id": auth0_user_id
                }
            )
            
            return customer
            
        except stripe.error.StripeError as e:
            logger.error(f"Stripe customer creation failed: {str(e)}")
            raise
            
    def _update_auth0_user_metadata(self, user_id, stripe_customer_id):
        """Update Auth0 user metadata with Stripe customer ID."""
        try:
            token = self._get_auth0_management_token()
            
            response = requests.patch(
                f"{settings.AUTH0_ISSUER.rstrip('/')}/api/v2/users/{user_id}",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {token}"
                },
                json={
                    "user_metadata": {
                        "stripe_customer_id": stripe_customer_id
                    }
                }
            )
            
            if response.status_code >= 400:
                logger.error(f"Auth0 user metadata update failed: {response.status_code} - {response.text}")
                raise Exception(f"Failed to update Auth0 user metadata: {response.text}")
                
            return True
            
        except Exception as e:
            logger.error(f"Error updating Auth0 user metadata: {str(e)}")
            raise
            
    def _assign_auth0_role(self, user_id, role_name):
        """Assign role to Auth0 user."""
        try:
            token = self._get_auth0_management_token()
            
            # First, get the role ID
            response = requests.get(
                f"{settings.AUTH0_ISSUER.rstrip('/')}/api/v2/roles",
                headers={
                    "Authorization": f"Bearer {token}"
                },
                params={
                    "name_filter": role_name
                }
            )
            
            if response.status_code >= 400:
                logger.error(f"Auth0 role lookup failed: {response.status_code} - {response.text}")
                raise Exception(f"Failed to find Auth0 role: {response.text}")
                
            roles = response.json()
            if not roles:
                logger.error(f"Auth0 role not found: {role_name}")
                raise Exception(f"Role {role_name} not found in Auth0")
                
            role_id = roles[0]["id"]
            
            # Assign the role to the user
            response = requests.post(
                f"{settings.AUTH0_ISSUER.rstrip('/')}/api/v2/users/{user_id}/roles",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {token}"
                },
                json={
                    "roles": [role_id]
                }
            )
            
            if response.status_code >= 400:
                logger.error(f"Auth0 role assignment failed: {response.status_code} - {response.text}")
                raise Exception(f"Failed to assign role to Auth0 user: {response.text}")
                
            return True
            
        except Exception as e:
            logger.error(f"Error assigning Auth0 role: {str(e)}")
            raise
