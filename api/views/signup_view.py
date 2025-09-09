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
from ..utils.logger import get_structured_logger
from ..models import User, Organization
from ..utils.common_utils import strip_organization_prefix
from ..utils.aws_utils import aws_account_manager
from ..utils.azure_utils import azure_subscription_manager
from ..serializers.signup_serializer import (
    SignupRequestSerializer,
    SignupResponseSerializer
)

logger = get_structured_logger()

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
        adviser_env = settings.ADVISER_ENV.lower()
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
            # Track what already exists vs what we create
            stripe_already_existed = False
            db_user_already_existed = False
            db_org_already_existed = False
            auth0_user_id = None
            stripe_customer = None

            # 1. Check if user already exists in Stripe
            try:
                stripe.api_key = settings.STRIPE_SECRET_KEY
                stripe_customers = stripe.Customer.list(email=user_email)
                if stripe_customers.data:
                    stripe_already_existed = True
                    stripe_customer = stripe_customers.data[0]
                    logger.warning("User already exists in Stripe, continuing signup process", user_email=user_email, endpoint="/api/v1/signup", method="POST")
            except stripe.error.StripeError as e:
                logger.error("Stripe error checking existing customer", user_email=user_email, error=str(e), endpoint="/api/v1/signup", method="POST")
                # Continue anyway, we'll handle Stripe creation later

            # 2. Check if user exists in Adviser database
            # Check if user exists in Adviser database using Django ORM
            try:
                existing_db_user = User.objects.select_related('org').get(email=user_email)
                db_user_already_existed = True
                auth0_user_id = existing_db_user.id
                logger.warning("User already exists in Adviser database, continuing signup process", user_email=user_email, user_status=existing_db_user.status, org_name=existing_db_user.org.name if existing_db_user.org else None, endpoint="/api/v1/signup", method="POST")
            except User.DoesNotExist:
                existing_db_user = None

            # 3. Check if organization exists in Adviser database using Django ORM
            try:
                existing_db_org = Organization.objects.get(name=prefixed_org_name)
                db_org_already_existed = True
                logger.warning("Organization already exists in Adviser database, continuing signup process", org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")
            except Organization.DoesNotExist:
                existing_db_org = None

            # 4. Create user in Auth0 (if not already existing in Adviser DB)
            if not db_user_already_existed:
                logger.info("Creating Auth0 user", user_email=user_email, endpoint="/api/v1/signup", method="POST")
                try:
                    auth0_user_id = self._create_auth0_user(user_name, user_email, user_password)
                    logger.debug("Auth0 user created", user_email=user_email, auth0_user_id=auth0_user_id, endpoint="/api/v1/signup", method="POST")
                except Exception as e:
                    if "user already exists" in str(e).lower():
                        logger.warning("Auth0 user already exists, fetching existing user ID", user_email=user_email, endpoint="/api/v1/signup", method="POST")
                        try:
                            auth0_user_id = self._get_auth0_user_id_by_email(user_email)
                            logger.info("Found existing Auth0 user ID", user_email=user_email, auth0_user_id=auth0_user_id, endpoint="/api/v1/signup", method="POST")
                        except Exception as fetch_error:
                            logger.error("Failed to fetch existing Auth0 user ID", user_email=user_email, error=str(fetch_error), endpoint="/api/v1/signup", method="POST")
                            # Fallback - this should be avoided
                            auth0_user_id = f"auth0|{user_email}"
                            logger.warning("Using fallback Auth0 ID", user_email=user_email, auth0_user_id=auth0_user_id, endpoint="/api/v1/signup", method="POST")
                    else:
                        raise e

            # 5. Create Stripe customer (if not already existing)
            if not stripe_already_existed:
                logger.info("Creating Stripe customer", user_email=user_email, endpoint="/api/v1/signup", method="POST")
                try:
                    stripe_customer = self._create_stripe_customer(user_name, user_email, auth0_user_id)
                    logger.debug("Stripe customer created", user_email=user_email, stripe_customer_id=stripe_customer.id, endpoint="/api/v1/signup", method="POST")
                except Exception as e:
                    if "customer already exists" in str(e).lower() or "email already exists" in str(e).lower():
                        logger.warning("Stripe customer already exists, continuing signup process", user_email=user_email, endpoint="/api/v1/signup", method="POST")
                        # Re-fetch the existing customer
                        stripe_customers = stripe.Customer.list(email=user_email)
                        if stripe_customers.data:
                            stripe_customer = stripe_customers.data[0]
                        else:
                            raise e
                    else:
                        raise e

            # 6. Update Auth0 user with Stripe customer ID (if we have both)
            if auth0_user_id and stripe_customer:
                try:
                    self._update_auth0_user_metadata(auth0_user_id, stripe_customer.id)
                except Exception as e:
                    logger.warning("Failed to update Auth0 metadata, continuing signup process", user_email=user_email, error=str(e), endpoint="/api/v1/signup", method="POST")

            # Handle AWS account creation based on environment variables
            aws_cust_acct = os.environ.get("AWS_CUST_ACCT")
            aws_cust_req_id = os.environ.get("AWS_CUST_REQ_ID")

            if aws_cust_acct is None:
                logger.error("AWS_CUST_ACCT environment variable is not set", user_email=user_email, endpoint="/api/v1/signup", method="POST")
                return Response(
                    {"error": "AWS_CUST_ACCT environment variable is required but not assigned"},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )

            if aws_cust_req_id is None:
                logger.error("AWS_CUST_REQ_ID environment variable is not set", user_email=user_email, endpoint="/api/v1/signup", method="POST")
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
                logger.info("Created AWS account", user_email=user_email, aws_account_id=aws_account_id, org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")
                logger.debug("AWS account request ID", user_email=user_email, aws_account_req_id=aws_account_req_id, endpoint="/api/v1/signup", method="POST")
            elif aws_cust_acct.lower() == "dynamic" or aws_cust_req_id.lower() == "dynamic":
                # Both variables must be "dynamic" or both must be static
                logger.error("AWS_CUST_ACCT and AWS_CUST_REQ_ID must both be 'dynamic' or both be static values", user_email=user_email, endpoint="/api/v1/signup", method="POST")
                return Response(
                    {"error": "AWS_CUST_ACCT and AWS_CUST_REQ_ID must both be 'dynamic' or both be static values"},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )
            else:
                # Use static AWS account values from environment variables
                aws_account_id = aws_cust_acct.strip()
                aws_account_req_id = aws_cust_req_id.strip()
                logger.info("Using static AWS account", user_email=user_email, aws_account_id=aws_account_id, org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")
                logger.info("Using static AWS request ID", user_email=user_email, aws_account_req_id=aws_account_req_id, org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")

                if not aws_account_id:
                    logger.error("AWS_CUST_ACCT environment variable is blank", user_email=user_email, endpoint="/api/v1/signup", method="POST")
                    return Response(
                        {"error": "AWS_CUST_ACCT environment variable cannot be blank"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR
                    )

                if not aws_account_req_id:
                    logger.error("AWS_CUST_REQ_ID environment variable is blank", user_email=user_email, endpoint="/api/v1/signup", method="POST")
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
                    logger.error("Azure environment variable is not set", user_email=user_email, variable_name=var_name, endpoint="/api/v1/signup", method="POST")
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
                logger.info("Created Azure subscription", user_email=user_email, azure_subscription_id=azure_subscription_id, org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")
                logger.debug("Azure subscription details", user_email=user_email, azure_subscription_result=azure_subscription_result, endpoint="/api/v1/signup", method="POST")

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

                logger.info("Created Azure application", user_email=user_email, azure_application_id=azure_application_id, org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")
            elif any(azure_dynamic_flags):
                # Mixed dynamic/static values are not allowed
                logger.error("All Azure environment variables must be 'dynamic' or all must be static values", user_email=user_email, endpoint="/api/v1/signup", method="POST")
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

                logger.info("Using static Azure subscription", user_email=user_email, azure_subscription_id=azure_subscription_id, org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")
                logger.info("Using static Azure client secret", user_email=user_email, azure_client_secret_preview=azure_client_secret[:10], org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")
                logger.info("Using static Azure role assignment ID", user_email=user_email, azure_role_assignment_id=azure_role_assignment_id, org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")
                logger.info("Using static Azure service principal ID", user_email=user_email, azure_service_principal_id=azure_service_principal_id, org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")
                logger.info("Using static Azure application ID", user_email=user_email, azure_application_id=azure_application_id, org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")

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
                        logger.error("Azure environment variable is blank", user_email=user_email, variable_name=var_name, endpoint="/api/v1/signup", method="POST")
                        return Response(
                            {"error": f"{var_name} environment variable cannot be blank"},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR
                        )

            # 7. Create organization in Adviser database (if not already existing and user is new)
            if not db_org_already_existed and not db_user_already_existed:
                org_status = "ACTIVE"
                envs = [aws_cust_acct, aws_cust_req_id, azure_cust_sub, azure_cust_application_id, azure_cust_client_secret, azure_cust_role_assignment_id, azure_cust_service_principal_id]
                for env in envs:
                    if env == "Dynamic":
                        org_status = "PENDING"
                        break

                logger.debug("Creating organization", user_email=user_email, org_name=prefixed_org_name, org_status=org_status, endpoint="/api/v1/signup", method="POST")

                # Create organization using Django ORM
                try:
                    new_org = Organization.objects.create(
                        name=prefixed_org_name,
                        admin_email=user_email,
                        stripe_customer_id=stripe_customer.id,
                        aws_account_id=aws_account_id,
                        aws_account_req_id=aws_account_req_id,
                        azure_subscription_id=azure_subscription_id,
                        azure_application_id=azure_application_id,
                        azure_client_secret=azure_client_secret,
                        azure_role_assignment_id=azure_role_assignment_id,
                        azure_service_principal_id=azure_service_principal_id,
                        azure_subscription_req_id=azure_subscription_req_id,
                        status=org_status,
                        bypass_payment_validation=False
                    )
                    logger.debug("Organization created in database", org_id=new_org.id, org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")
                except Exception as e:
                    if "duplicate" in str(e).lower() or "already exists" in str(e).lower():
                        logger.warning("Organization already exists in Adviser database during creation, continuing signup process", org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")
                        db_org_already_existed = True
                    else:
                        raise e

            # Get the organization ID (whether created or existing)
            if db_user_already_existed:
                # User was invited - use their existing organization
                org = {"id": existing_db_user.org_id}
                logger.info("Using existing organization for invited user", org_id=org['id'], user_email=user_email, endpoint="/api/v1/signup", method="POST")
            else:
                # New user - get organization by name using Django ORM
                try:
                    org_obj = Organization.objects.get(name=prefixed_org_name)
                    org = {"id": org_obj.id}
                except Organization.DoesNotExist:
                    logger.error("Organization not found after creation", org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")
                    return Response(
                        {"error": "Organization creation failed"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR
                    )

            # 8. Create user in Adviser database (if not already existing)
            if not db_user_already_existed:
                # Check if email contains "integration" and "adviser.sh" for auto-activation
                # Only allow auto-activation in non-production environments
                user_status = "PENDING"
                adviser_env = settings.ADVISER_ENV.lower()
                adviser_phase = settings.ADVISER_PHASE.upper()

                if (("integration" in user_email.lower() or "staging" in user_email.lower()) and "adviser.sh" in user_email.lower() and adviser_env == "stage" and adviser_phase == "BETA"):
                    user_status = "ACTIVE"
                    logger.info("Auto-activating integration user", user_email=user_email, adviser_env=adviser_env, adviser_phase=adviser_phase, endpoint="/api/v1/signup", method="POST")
                    logger.debug("User status set", user_email=user_email, user_status=user_status, endpoint="/api/v1/signup", method="POST")
                elif ("integration" in user_email.lower() or "staging" in user_email.lower()) and "adviser.sh" in user_email.lower():
                    logger.warning("Integration email detected but not auto-activating due to environment", user_email=user_email, adviser_env=adviser_env, adviser_phase=adviser_phase, endpoint="/api/v1/signup", method="POST")

                logger.debug("User will be created with status", user_email=user_email, user_status=user_status, endpoint="/api/v1/signup", method="POST")

                # Create user using Django ORM
                try:
                    new_user = User.objects.create(
                        id=auth0_user_id,
                        email=user_email,
                        name=user_name,
                        org_id=org["id"],
                        roles='{}',
                        status=user_status
                    )
                    logger.debug("User created in database", user_id=new_user.id, user_email=user_email, user_status=user_status, org_name=prefixed_org_name, endpoint="/api/v1/signup", method="POST")
                except Exception as e:
                    if "duplicate" in str(e).lower() or "already exists" in str(e).lower():
                        logger.warning("User already exists in Adviser database, continuing signup process", user_email=user_email, endpoint="/api/v1/signup", method="POST")
                        db_user_already_existed = True
                    else:
                        raise e
            else:
                # Get existing user status for response
                user_status = existing_db_user.status

                # Check if existing user should be auto-activated for integration testing
                adviser_env = settings.ADVISER_ENV.lower()
                adviser_phase = settings.ADVISER_PHASE.upper()

                if (user_status == "PENDING" and ("integration" in user_email.lower() or "staging" in user_email.lower()) and "adviser.sh" in user_email.lower() and
                    adviser_env == "stage" and adviser_phase == "BETA"):
                    logger.info("Auto-activating existing integration user", user_email=user_email, adviser_env=adviser_env, adviser_phase=adviser_phase, endpoint="/api/v1/signup", method="POST")

                    # Update user status to ACTIVE (will be reverted if Auth0 verification fails)
                    # Update user status using Django ORM
                    try:
                        User.objects.filter(email=user_email).update(status="ACTIVE")
                        user_status = "ACTIVE"
                        logger.info("Updated existing user status to ACTIVE", user_email=user_email, endpoint="/api/v1/signup", method="POST")
                    except Exception as e:
                        logger.warning("Failed to update user status, continuing signup process", user_email=user_email, error=str(e), endpoint="/api/v1/signup", method="POST")

            # 9. Auto-verify email for integration test users
            adviser_env = settings.ADVISER_ENV.lower()
            adviser_phase = settings.ADVISER_PHASE.upper()

            # Check if this is an integration test user that should be auto-verified
            if ("staging" in user_email.lower() and "adviser.sh" in user_email.lower() and
                adviser_env == "stage" and adviser_phase == "BETA"):
                logger.info("Auto-verifying email for integration test user", user_email=user_email, auth0_user_id=auth0_user_id, endpoint="/api/v1/signup", method="POST")
                try:
                    # Always try to verify email for integration users, whether new or existing
                    if auth0_user_id:
                        logger.info("Calling Auth0 email verification API", user_email=user_email, auth0_user_id=auth0_user_id, endpoint="/api/v1/signup", method="POST")
                        self._verify_auth0_user_email(auth0_user_id)
                        logger.info("Email auto-verified successfully for integration user", user_email=user_email, endpoint="/api/v1/signup", method="POST")
                    else:
                        logger.error("Cannot auto-verify email - no Auth0 user ID available", user_email=user_email, endpoint="/api/v1/signup", method="POST")
                        # Revert user status to PENDING if Auth0 verification fails
                        if db_user_already_existed and user_status == "ACTIVE":
                            self._revert_user_status_to_pending(user_email)
                            user_status = "PENDING"
                except Exception as e:
                    logger.error("Failed to auto-verify email for integration user, continuing signup process", user_email=user_email, error=str(e), endpoint="/api/v1/signup", method="POST")
                    logger.error("Full exception details", user_email=user_email, exception_class=e.__class__.__name__, error=str(e), endpoint="/api/v1/signup", method="POST")

                    # Revert user status to PENDING if Auth0 verification fails
                    if db_user_already_existed and user_status == "ACTIVE":
                        try:
                            self._revert_user_status_to_pending(user_email)
                            user_status = "PENDING"
                            logger.info("Reverted user status to PENDING due to Auth0 verification failure", user_email=user_email, endpoint="/api/v1/signup", method="POST")
                        except Exception as revert_error:
                            logger.error("Failed to revert user status", user_email=user_email, error=str(revert_error), endpoint="/api/v1/signup", method="POST")
            else:
                logger.info("Skipping email auto-verification - not a staging integration user", user_email=user_email, adviser_env=adviser_env, adviser_phase=adviser_phase, endpoint="/api/v1/signup", method="POST")

            # 10. Assign beta-user role if in beta phase (only for new users in Adviser DB)
            if settings.ADVISER_PHASE.upper() == "BETA" and not db_user_already_existed:
                try:
                    self._assign_auth0_role(auth0_user_id, "Beta-User")
                except Exception as e:
                    logger.warning("Failed to assign beta role, continuing signup process", user_email=user_email, error=str(e), endpoint="/api/v1/signup", method="POST")

            # 10. Return appropriate response based on what was created vs existed
            user_data = {
                "id": auth0_user_id,
                "email": user_email,
                "name": user_name,
                "status": user_status,
                "organization": {
                    "name": strip_organization_prefix(prefixed_org_name),
                    "stripe_customer_id": stripe_customer.id if stripe_customer else None,
                    "admin_email": user_email
                }
            }

            # Determine the appropriate response message
            if db_user_already_existed and db_org_already_existed and stripe_already_existed:
                message = "User already exists. Nothing done."
                logger.info("Signup verified for existing user", user_email=user_email, endpoint="/api/v1/signup", method="POST")
            elif db_user_already_existed:
                message = "User signup was partially-complete. Continued and completed."
                logger.info("Partial signup completed for user", user_email=user_email, endpoint="/api/v1/signup", method="POST")
            else:
                message = "User signup completed successfully."
                logger.info("New user created successfully", user_email=user_email, endpoint="/api/v1/signup", method="POST")

            return Response({
                "message": message,
                "user": user_data
            }, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error("Error creating user", user_email=user_email, error=str(e), endpoint="/api/v1/signup", method="POST")
            logger.error("User signup error context", user_email=user_email, org_name=user_organization_name, endpoint="/api/v1/signup", method="POST")
            logger.debug("Full exception details", user_email=user_email, exception_class=e.__class__.__name__, error=str(e), endpoint="/api/v1/signup", method="POST")
            return Response({"error": f"Internal Server Error: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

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
                logger.error("Auth0 management token request failed", status_code=response.status_code, response_text=response.text, endpoint="/api/v1/signup", method="POST")
                raise Exception("Failed to get Auth0 management token")

            return response.json()["access_token"]
        except Exception as e:
            logger.error("Error getting Auth0 management token", error=str(e), endpoint="/api/v1/signup", method="POST")
            raise

    def _create_auth0_user(self, name, email, password):
        """Create user in Auth0."""
        try:
            token = self._get_auth0_management_token()

            response = requests.post(
                f"{settings.AUTH0_ISSUER}/api/v2/users",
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
                logger.error("Auth0 user creation failed", status_code=response.status_code, response_text=response.text, endpoint="/api/v1/signup", method="POST")
                raise Exception(f"Failed to create user in Auth0: {response.text}")

            return response.json()["user_id"]

        except Exception as e:
            logger.error("Error creating Auth0 user", error=str(e), endpoint="/api/v1/signup", method="POST")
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
            logger.error("Stripe customer creation failed", error=str(e), endpoint="/api/v1/signup", method="POST")
            raise

    def _update_auth0_user_metadata(self, user_id, stripe_customer_id):
        """Update Auth0 user metadata with Stripe customer ID."""
        try:
            token = self._get_auth0_management_token()

            response = requests.patch(
                f"{settings.AUTH0_ISSUER}/api/v2/users/{user_id}",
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
                logger.error("Auth0 user metadata update failed", status_code=response.status_code, response_text=response.text, endpoint="/api/v1/signup", method="POST")
                raise Exception(f"Failed to update Auth0 user metadata: {response.text}")

            return True

        except Exception as e:
            logger.error("Error updating Auth0 user metadata", error=str(e), endpoint="/api/v1/signup", method="POST")
            raise

    def _assign_auth0_role(self, user_id, role_name):
        """Assign role to Auth0 user."""
        try:
            token = self._get_auth0_management_token()

            # First, get the role ID
            response = requests.get(
                f"{settings.AUTH0_ISSUER}/api/v2/roles",
                headers={
                    "Authorization": f"Bearer {token}"
                },
                params={
                    "name_filter": role_name
                }
            )

            if response.status_code >= 400:
                logger.error("Auth0 role lookup failed", status_code=response.status_code, response_text=response.text, endpoint="/api/v1/signup", method="POST")
                raise Exception(f"Failed to find Auth0 role: {response.text}")

            roles = response.json()
            if not roles:
                logger.error("Auth0 role not found", role_name=role_name, endpoint="/api/v1/signup", method="POST")
                raise Exception(f"Role {role_name} not found in Auth0")

            role_id = roles[0]["id"]

            # Assign the role to the user
            response = requests.post(
                f"{settings.AUTH0_ISSUER}/api/v2/users/{user_id}/roles",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {token}"
                },
                json={
                    "roles": [role_id]
                }
            )

            if response.status_code >= 400:
                logger.error("Auth0 role assignment failed", status_code=response.status_code, response_text=response.text, endpoint="/api/v1/signup", method="POST")
                raise Exception(f"Failed to assign role to Auth0 user: {response.text}")

            return True

        except Exception as e:
            logger.error("Error assigning Auth0 role", error=str(e), endpoint="/api/v1/signup", method="POST")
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
                logger.error("Auth0 email verification failed", status_code=response.status_code, response_text=response.text, endpoint="/api/v1/signup", method="POST")
                raise Exception(f"Failed to verify Auth0 user email: {response.text}")

            logger.debug("Auth0 user email verified successfully", user_id=user_id, endpoint="/api/v1/signup", method="POST")
            return True

        except Exception as e:
            logger.error("Error verifying Auth0 user email", error=str(e), endpoint="/api/v1/signup", method="POST")
            raise

    def _revert_user_status_to_pending(self, user_email):
        """Revert user status to PENDING in Adviser database."""
        try:
            # Update user status using Django ORM
            User.objects.filter(email=user_email).update(status="PENDING")
            logger.info("Reverted user status to PENDING", user_email=user_email, endpoint="/api/v1/signup", method="POST")
        except Exception as e:
            logger.error("Failed to revert user status", user_email=user_email, error=str(e), endpoint="/api/v1/signup", method="POST")
            raise

    def _get_auth0_user_id_by_email(self, email):
        """Get Auth0 user ID by email address."""
        try:
            token = self._get_auth0_management_token()

            # Search for user by email
            response = requests.get(
                f"{settings.AUTH0_ISSUER}/api/v2/users-by-email",
                headers={
                    "Authorization": f"Bearer {token}"
                },
                params={
                    "email": email
                }
            )

            if response.status_code >= 400:
                logger.error("Auth0 user lookup failed", status_code=response.status_code, response_text=response.text, endpoint="/api/v1/signup", method="POST")
                raise Exception(f"Failed to lookup Auth0 user: {response.text}")

            users = response.json()
            if not users:
                raise Exception(f"No Auth0 user found for email: {email}")

            # Return the first user's ID (should only be one)
            user_id = users[0]["user_id"]
            logger.debug("Found Auth0 user ID", user_id=user_id, email=email, endpoint="/api/v1/signup", method="POST")
            return user_id

        except Exception as e:
            logger.error("Error looking up Auth0 user by email", error=str(e), endpoint="/api/v1/signup", method="POST")
            raise
