import boto3
import traceback
from botocore.exceptions import ClientError
from django.http import JsonResponse
from functools import wraps

from .aws_utils import aws_account_manager
from .azure_utils import azure_subscription_manager
from .logger import get_structured_logger
from ..models import User, Organization

# Get logger instance
logger = get_structured_logger()

def check_activated_account(view_func):
    """
    Django middleware decorator to check if AWS account is activated.
    If it is, a new IAM user is created and the user and organization status are updated to ACTIVE.

    Args:
        view_func: The view function to wrap

    Returns:
        The wrapped function
    """
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        # Extract user ID from authentication payload
        user_id = None

        # # Log authentication details for debugging
        # logger.debug("User object details", operation="auth_extraction", service="auth", user_object=getattr(request, 'user', None))
        # logger.debug("Auth object details", operation="auth_extraction", service="auth", auth_object=getattr(request, 'auth', None))
        #
        # # Get user ID from Django's user object
        # if hasattr(request, 'user') and request.user:
        #     if hasattr(request.user, 'id'):
        #         user_id = request.user.id
        #     # Some Django authentication backends may have a different structure
        #     elif hasattr(request.user, 'payload') and isinstance(request.user.payload, dict):
        #         user_id = request.user.payload.get('sub')
        #
        # # If still no user_id, try to get it from the auth token
        # if not user_id and hasattr(request, 'auth'):
        #     if hasattr(request.auth, 'payload') and isinstance(request.auth.payload, dict):
        #         user_id = request.auth.payload.get('sub')
        #     # Directly access token if it's a string dictionary
        #     elif isinstance(request.auth, dict):
        #         user_id = request.auth.get('sub')

        # If still no user_id, attempt to manually decode the Authorization header
        # This might be needed if the auth middleware hasn't fully processed the request
        if not user_id:
            try:
                from jose import jwt
                auth_header = request.META.get('HTTP_AUTHORIZATION')
                if auth_header and auth_header.startswith('Bearer '):
                    token = auth_header.split()[1]
                    # Just extract the sub claim without verification for this step
                    payload = jwt.get_unverified_claims(token)
                    user_id = payload.get('sub')
                    logger.debug("Extracted user_id directly from Authorization header", operation="auth_extraction", service="auth", user_id=user_id)
            except Exception as e:
                logger.error("Error extracting user_id from Authorization header", operation="auth_extraction", service="auth", error=str(e))

        if not user_id:
            logger.warning("Failed to extract user_id", operation="auth_extraction", service="auth")
            return JsonResponse({"error": "Unauthorized"}, status=401)
        else:
            logger.info("Extracted user_id for account activation check", operation="account_activation", service="auth", user_id=user_id)

        try:
            # Get the user and organization using Django ORM
            logger.debug("Checking User in DB using Django ORM", operation="account_activation", service="auth", user_id=user_id)

            # Find the user with organization data
            user_obj = User.objects.select_related('org').get(id=user_id)

            logger.debug("Found user in organization", operation="account_activation", service="auth", user_id=user_obj.id, org_id=user_obj.org.id)

            user = {
                "id": user_obj.id,
                "name": user_obj.name,
                "org_id": user_obj.org.id,
                "aws_user_id": user_obj.aws_user_id
            }

            logger.debug("Found organization", operation="account_activation", service="auth", org_name=user_obj.org.name, org_status=user_obj.org.status)

            organization = {
                "id": user_obj.org.id,
                "name": user_obj.org.name,
                "status": user_obj.org.status,
                "aws_account_id": user_obj.org.aws_account_id,
                "aws_account_req_id": user_obj.org.aws_account_req_id,
                "azure_subscription_id": user_obj.org.azure_subscription_id,
                "azure_application_id": user_obj.org.azure_application_id,
                "azure_client_secret": user_obj.org.azure_client_secret,
                "azure_service_principal_id": user_obj.org.azure_service_principal_id,
                "azure_role_assignment_id": user_obj.org.azure_role_assignment_id
            }

            # User has already activated the account
            if organization["status"] == "ACTIVE":
                logger.debug("Organization is already ACTIVE, proceeding", operation="account_activation", service="auth", org_name=organization['name'])
                return view_func(request, *args, **kwargs)

            logger.debug("Organization needs activation, checking AWS account", operation="account_activation", service="auth", org_name=organization['name'], org_status=organization['status'])

            # Create azure application if needed
            azure_application = None
            if not organization["azure_application_id"]:
                try:
                    # Create Azure application using our implemented service
                    azure_application = azure_subscription_manager.create_azure_application(
                        organization["name"],
                        organization["azure_subscription_id"]
                    )

                    # Register subscription with Microsoft.Storage
                    azure_subscription_manager.register_subscription_with_resource(
                        organization["azure_subscription_id"],
                        "Microsoft.Storage"
                    )
                except Exception as e:
                    logger.error("Error creating Azure application", operation="azure_app_creation", service="azure", error=str(e), org_name=organization['name'])
                    # Continue without failing the entire process

            # Create organizations client
            session = boto3.Session()
            organizations_client = session.client('organizations')

            # Get status of account creation
            try:
                logger.debug("Checking AWS account status", operation="aws_account_check", service="aws", aws_account_req_id=organization['aws_account_req_id'])
                describe_response = organizations_client.describe_create_account_status(
                    CreateAccountRequestId=organization["aws_account_req_id"]
                )
                logger.debug("AWS account status response", operation="aws_account_check", service="aws", response=str(describe_response))

                # Check state of account creation
                account_status = describe_response.get('CreateAccountStatus', {})
                state = account_status.get('State')
                account_id = account_status.get('AccountId')

                if state == 'SUCCEEDED' and account_id:
                    # Assume role
                    logger.debug("AWS account creation succeeded, assuming role", operation="aws_role_assumption", service="aws", account_id=account_id)

                    # Create STS client
                    sts_client = session.client('sts')

                    # Construct role ARN
                    role_arn = f"arn:aws:iam::{account_id}:role/OrganizationAccountAccessRole"

                    # Assume role
                    try:
                        assume_role_response = sts_client.assume_role(
                            RoleArn=role_arn,
                            RoleSessionName="AdviserCloudProxySession"
                        )

                        credentials = assume_role_response['Credentials']

                        # Create IAM client with assumed role credentials
                        iam_client = session.client(
                            'iam',
                            aws_access_key_id=credentials['AccessKeyId'],
                            aws_secret_access_key=credentials['SecretAccessKey'],
                            aws_session_token=credentials['SessionToken']
                        )

                        # Create IAM user with unique username
                        # Use first name + user ID for readability and uniqueness
                        # Sanitize to only allowed IAM username characters: alphanumeric + +=,.@_-
                        import re
                        first_name = re.sub(r'[^a-zA-Z0-9+=,.@_-]', '', user_obj.name.split(" ")[0])
                        clean_user_id = re.sub(r'[^a-zA-Z0-9+=,.@_-]', '', str(user_obj.id))
                        username = f"{first_name}-{clean_user_id}"
                        try:
                            create_user_response = iam_client.create_user(
                                UserName=username
                            )
                        except ClientError as e:
                            if e.response['Error']['Code'] == 'EntityAlreadyExists':
                                logger.warning("IAM user already exists in organization", operation="iam_user_creation", service="aws", username=username)
                                return JsonResponse({"error": "User with that name in that org already exists"}, status=409)
                            else:
                                # Re-raise other AWS errors
                                raise

                        try:
                            # Update user in the database using Django ORM
                            aws_user_id = create_user_response['User']['UserId']
                            logger.debug("Created IAM user", operation="iam_user_creation", service="aws", username=username, aws_user_id=aws_user_id)

                            # Update user with Django ORM
                            User.objects.filter(id=user_obj.id).update(aws_user_id=aws_user_id)
                            logger.debug("Updated user with AWS user ID", operation="user_update", service="database", user_id=user_obj.id, aws_user_id=aws_user_id)

                            # Update organization in the database
                            logger.debug("Updating organization status to ACTIVE", operation="org_update", service="database", org_name=organization['name'])
                            # Update organization using Django ORM
                            org_update_fields = {
                                "status": "ACTIVE",
                                "aws_account_id": account_id
                            }

                            # Add Azure application info if available
                            if azure_application:
                                org_update_fields.update({
                                    "azure_application_id": azure_application.get('azure_application_id'),
                                    "azure_client_secret": azure_application.get('azure_client_secret'),
                                    "azure_service_principal_id": azure_application.get('azure_service_principal_id'),
                                    "azure_role_assignment_id": azure_application.get('azure_role_assignment_id')
                                })

                            # Update organization
                            Organization.objects.filter(id=organization["id"]).update(**org_update_fields)
                            logger.info("Successfully activated organization and user account", operation="account_activation", service="auth", org_name=organization['name'], user_id=user_obj.id)

                            # Continue to the view
                            return view_func(request, *args, **kwargs)

                        except Exception as e:
                            logger.error("Database error updating user/organization", operation="database_update", service="database", error=str(e))
                            logger.error(traceback.format_exc())
                            return JsonResponse({"error": "Failed to update database"}, status=500)

                    except ClientError as e:
                        logger.error("Error assuming role or creating IAM user", operation="aws_role_assumption", service="aws", error=str(e))
                        return JsonResponse({"error": "Failed to setup AWS account"}, status=500)

                elif state == 'FAILED':
                    logger.error("AWS account creation failed", operation="aws_account_creation", service="aws", org_name=organization['name'])
                    return JsonResponse({
                        "error": "Failed to create AWS account. Please contact support."
                    }, status=500)

                else:
                    logger.info("AWS account creation still in progress", operation="aws_account_creation", service="aws", state=state, org_name=organization['name'])
                    return JsonResponse({
                        "error": "Account not activated. Please try again later"
                    }, status=403)

            except ClientError as e:
                logger.error("Error describing account creation status", operation="aws_account_check", service="aws", error=str(e))
                return JsonResponse({"error": "Failed to check AWS account status"}, status=500)

        except User.DoesNotExist:
            logger.error("User not found", operation="account_activation", service="database", user_id=user_id)
            return JsonResponse({"error": "User not found"}, status=400)
        except Exception as e:
            logger.error("Error in account activation check", operation="account_activation", service="auth", user_id=user_id, error=str(e))
            logger.error("Exception details in account activation", operation="account_activation", service="auth", exception_type=e.__class__.__name__, error=str(e))
            logger.error(traceback.format_exc())
            return JsonResponse({"error": "Internal Server Error"}, status=500)

    return wrapper
