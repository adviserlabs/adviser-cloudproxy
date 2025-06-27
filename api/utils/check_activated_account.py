import boto3
import logging
import traceback
from botocore.exceptions import ClientError
from django.http import JsonResponse
from functools import wraps
from sqlalchemy import text

from .aws_utils import aws_account_manager
from .azure_utils import azure_subscription_manager
from .logger import LoggerSingleton
from ..services.database import get_db

# Get logger instance
logger = LoggerSingleton.get_logger()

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
        # logger.debug(f"User object: {getattr(request, 'user', None)}")
        # logger.debug(f"Auth object: {getattr(request, 'auth', None)}")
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
                    logger.debug(f"Extracted user_id={user_id} directly from Authorization header")
            except Exception as e:
                logger.error(f"Error extracting user_id from Authorization header: {str(e)}")

        if not user_id:
            logger.warning(f"Failed to extract user_id")
            return JsonResponse({"error": "Unauthorized"}, status=401)
        else:
            logger.info(f"check_activated_account: Extracted user_id={user_id}")

        # Database connection
        db = None

        try:
            # Get database session
            db = next(get_db())

            # Get the user and organization using SQLAlchemy
            logger.debug(f"check_activated_account: Checking User in DB {user_id} using SQLAlchemy")

            # Find the user
            user_query = text("""
                SELECT id, name, org_id, aws_user_id
                FROM user
                WHERE id = :user_id
            """)
            user_result = db.execute(user_query, {"user_id": user_id}).fetchone()

            if not user_result:
                logger.error(f"check_activated_account: User with ID {user_id} not found in the database")
                return JsonResponse({"error": "User not found"}, status=400)

            logger.debug(f"check_activated_account: Found user {user_result[0]} in org {user_result[2]}")

            user = {
                "id": user_result[0],
                "name": user_result[1],
                "org_id": user_result[2],
                "aws_user_id": user_result[3]
            }

            # Find the organization
            org_query = text("""
                SELECT id, name, status, aws_account_id, aws_account_req_id,
                       azure_subscription_id, azure_application_id, azure_client_secret,
                       azure_service_principal_id, azure_role_assignment_id
                FROM organization
                WHERE id = :org_id
            """)
            org_result = db.execute(org_query, {"org_id": user["org_id"]}).fetchone()

            if not org_result:
                logger.error(f"check_activated_account: Organization with ID {user['org_id']} not found in the database")
                return JsonResponse({"error": "Organization not found"}, status=400)

            logger.debug(f"check_activated_account: Found organization {org_result[1]} with status: '{org_result[2]}'")

            organization = {
                "id": org_result[0],
                "name": org_result[1],
                "status": org_result[2],
                "aws_account_id": org_result[3],
                "aws_account_req_id": org_result[4],
                "azure_subscription_id": org_result[5],
                "azure_application_id": org_result[6],
                "azure_client_secret": org_result[7],
                "azure_service_principal_id": org_result[8],
                "azure_role_assignment_id": org_result[9]
            }

            # User has already activated the account
            if organization["status"] == "ACTIVE":
                logger.debug(f"check_activated_account: Organization {organization['name']} is already ACTIVE, proceeding")
                db.close()
                return view_func(request, *args, **kwargs)

            logger.debug(f"check_activated_account: Organization {organization['name']} status is '{organization['status']}', checking AWS account activation")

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
                    logger.error(f"Error creating Azure application: {str(e)}")
                    # Continue without failing the entire process

            # Create organizations client
            organizations_client = boto3.client('organizations')

            # Get status of account creation
            try:
                logger.debug(f"check_activated_account: Checking AWS account status for request ID: {organization['aws_account_req_id']}")
                describe_response = organizations_client.describe_create_account_status(
                    CreateAccountRequestId=organization["aws_account_req_id"]
                )
                logger.debug(f"check_activated_account: describeCommandResponse={describe_response}")

                # Check state of account creation
                account_status = describe_response.get('CreateAccountStatus', {})
                state = account_status.get('State')
                account_id = account_status.get('AccountId')

                if state == 'SUCCEEDED' and account_id:
                    # Assume role
                    logger.debug(f"check_activated_account: AWS account creation SUCCEEDED, assuming role of aws_account_id={account_id}")

                    # Create STS client
                    sts_client = boto3.client('sts')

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
                        iam_client = boto3.client(
                            'iam',
                            aws_access_key_id=credentials['AccessKeyId'],
                            aws_secret_access_key=credentials['SecretAccessKey'],
                            aws_session_token=credentials['SessionToken']
                        )

                        # Create IAM user with unique username
                        # Use first name + user ID for readability and uniqueness
                        # Sanitize to only allowed IAM username characters: alphanumeric + +=,.@_-
                        import re
                        first_name = re.sub(r'[^a-zA-Z0-9+=,.@_-]', '', user["name"].split(" ")[0])
                        clean_user_id = re.sub(r'[^a-zA-Z0-9+=,.@_-]', '', str(user['id']))
                        username = f"{first_name}-{clean_user_id}"
                        try:
                            create_user_response = iam_client.create_user(
                                UserName=username
                            )
                        except ClientError as e:
                            if e.response['Error']['Code'] == 'EntityAlreadyExists':
                                logger.warning(f"IAM user {username} already exists in organization")
                                return JsonResponse({"error": "User with that name in that org already exists"}, status=409)
                            else:
                                # Re-raise other AWS errors
                                raise

                        try:
                            # Update user in the database
                            aws_user_id = create_user_response['User']['UserId']
                            logger.debug(f"check_activated_account: Created IAM user {username} with ID {aws_user_id}")

                            update_user_query = text("""
                                UPDATE user
                                SET aws_user_id = :aws_user_id
                                WHERE id = :user_id
                            """)
                            db.execute(update_user_query, {
                                "aws_user_id": aws_user_id,
                                "user_id": user["id"]
                            })
                            logger.debug(f"check_activated_account: Updated user {user['id']} with aws_user_id {aws_user_id}")

                            # Update organization in the database
                            logger.debug(f"check_activated_account: Updating organization {organization['name']} status to ACTIVE")
                            update_org_params = {
                                "status": "ACTIVE",
                                "aws_account_id": account_id,
                                "org_id": organization["id"]
                            }

                            # Add Azure application info if available
                            if azure_application:
                                update_org_params.update({
                                    "azure_application_id": azure_application.get('azure_application_id'),
                                    "azure_client_secret": azure_application.get('azure_client_secret'),
                                    "azure_service_principal_id": azure_application.get('azure_service_principal_id'),
                                    "azure_role_assignment_id": azure_application.get('azure_role_assignment_id')
                                })

                                update_org_query = text("""
                                    UPDATE organization
                                    SET status = :status,
                                        aws_account_id = :aws_account_id,
                                        azure_application_id = :azure_application_id,
                                        azure_client_secret = :azure_client_secret,
                                        azure_service_principal_id = :azure_service_principal_id,
                                        azure_role_assignment_id = :azure_role_assignment_id
                                    WHERE id = :org_id
                                """)
                            else:
                                update_org_query = text("""
                                    UPDATE organization
                                    SET status = :status,
                                        aws_account_id = :aws_account_id
                                    WHERE id = :org_id
                                """)

                            db.execute(update_org_query, update_org_params)

                            # Commit the transaction
                            db.commit()
                            logger.info(f"check_activated_account: Successfully activated organization {organization['name']} and user account")

                            # Continue to the view
                            db.close()
                            return view_func(request, *args, **kwargs)

                        except Exception as e:
                            # Rollback the transaction
                            db.rollback()
                            logger.error(f"Database error updating user/organization: {str(e)}")
                            logger.error(traceback.format_exc())
                            return JsonResponse({"error": "Failed to update database"}, status=500)

                    except ClientError as e:
                        logger.error(f"Error assuming role or creating IAM user: {str(e)}")
                        return JsonResponse({"error": "Failed to setup AWS account"}, status=500)

                elif state == 'FAILED':
                    logger.error(f"check_activated_account: AWS account creation FAILED for organization {organization['name']}")
                    return JsonResponse({
                        "error": "Failed to create AWS account. Please contact support."
                    }, status=500)

                else:
                    logger.info(f"check_activated_account: AWS account creation still in progress (state: {state}) for organization {organization['name']}")
                    return JsonResponse({
                        "error": "Account not activated. Please try again later"
                    }, status=403)

            except ClientError as e:
                logger.error(f"Error describing account creation status: {str(e)}")
                return JsonResponse({"error": "Failed to check AWS account status"}, status=500)

        except Exception as e:
            logger.error(f"check_activated_account: Error for user {user_id}: {str(e)}")
            logger.error(f"check_activated_account: Exception details: {e.__class__.__name__}: {str(e)}")
            logger.error(traceback.format_exc())
            return JsonResponse({"error": "Internal Server Error"}, status=500)

        finally:
            # Ensure the database connection is closed
            if db:
                try:
                    db.close()
                except Exception:
                    pass

    return wrapper
