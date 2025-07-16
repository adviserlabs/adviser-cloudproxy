import os
import secrets
import boto3
from botocore.exceptions import ClientError
from django.conf import settings
from ..utils.logger import get_structured_logger

logger = get_structured_logger()

class AWSAccountManager:
    """
    Utility class for managing AWS accounts through AWS Organizations.
    """

    def __init__(self):
        """Initialize AWS clients with appropriate credentials."""
        try:
            # AWS credentials should be configured in environment or via boto3 configuration
            self.organizations_client = boto3.client('organizations')
            logger.debug("AWS Organizations client initialized successfully", aws_service="organizations", operation="client_init")
        except Exception as e:
            logger.error("Failed to initialize AWS Organizations client", aws_service="organizations", operation="client_init", error=str(e))
            raise

    def create_account(self, email, account_name, role_name="OrganizationAccountAccessRole"):
        """
        Create a new AWS account under the organization.

        Args:
            email: Email address for the account root user
            account_name: Name for the new account
            role_name: Name of the IAM role that will be created in the new account

        Returns:
            dict: Account creation details including account ID
        """
        try:
            response = self.organizations_client.create_account(
                Email=email,
                AccountName=account_name,
                RoleName=role_name,
                IamUserAccessToBilling='ALLOW'  # Allow IAM users to access billing
            )

            # Get the request ID to track the status
            create_account_request_id = response.get('CreateAccountStatus', {}).get('Id')

            if not create_account_request_id:
                raise Exception("Failed to get account creation request ID")

            # Check the status of the account creation
            account_id = self._wait_for_account_creation(create_account_request_id)

            logger.info("Successfully created AWS account", aws_service="organizations", operation="create_account", account_id=account_id, email=email, role_name=role_name)

            return {
                "account_id": account_id,
                "email": email,
                "role_name": role_name,
                "aws_account_req_id": create_account_request_id  # Include the request ID in the response
            }

        except ClientError as e:
            logger.error("AWS API error creating account", aws_service="organizations", operation="create_account", error=str(e), email=email, account_name=account_name)
            raise Exception(f"AWS account creation failed: {str(e)}")
        except Exception as e:
            logger.error("Error creating AWS account", aws_service="organizations", operation="create_account", error=str(e), email=email, account_name=account_name)
            raise

    def _wait_for_account_creation(self, request_id, max_attempts=20, delay=6):
        """
        Poll the Organizations API to check account creation status.

        Args:
            request_id: The request ID from create_account response
            max_attempts: Maximum number of polling attempts
            delay: Delay between polling attempts in seconds

        Returns:
            str: The created account ID
        """
        import time

        for attempt in range(max_attempts):
            try:
                response = self.organizations_client.describe_create_account_status(
                    CreateAccountRequestId=request_id
                )

                status = response.get('CreateAccountStatus', {})
                state = status.get('State', '')

                if state == 'SUCCEEDED':
                    return status.get('AccountId')

                if state == 'FAILED':
                    reason = status.get('FailureReason', 'Unknown error')
                    raise Exception(f"Account creation failed: {reason}")

                # Still in progress, wait before checking again
                logger.debug("Account creation in progress", aws_service="organizations", operation="wait_for_account_creation", request_id=request_id, attempt=attempt+1, max_attempts=max_attempts, state=state)
                time.sleep(delay)

            except ClientError as e:
                logger.error("AWS API error checking account status", aws_service="organizations", operation="wait_for_account_creation", request_id=request_id, error=str(e), attempt=attempt+1)
                raise Exception(f"Failed to check account creation status: {str(e)}")

        raise Exception(f"Timed out waiting for account creation after {max_attempts} attempts")

# Singleton instance
aws_account_manager = AWSAccountManager()