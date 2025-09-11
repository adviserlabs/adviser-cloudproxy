import os
import boto3
import traceback
from ..models import User, Organization
from ..utils.logger import get_structured_logger

logger = get_structured_logger()

class AWSService:
    def __init__(self):
        self.aws_organization_access_role = os.environ.get("AWS_ORGANIZATION_ACCESS_ROLE", "OrganizationAccountAccessRole")

    def get_role_arn(self, account_id, role):
        """Get AWS role ARN from account ID and role name"""
        return f"arn:aws:iam::{account_id}:role/{role}"

    def assume_role(self, account_id, role_name):
        """Assume the specified AWS role"""
        sts_client = boto3.client('sts')
        role_arn = self.get_role_arn(account_id, role_name)

        try:
            logger.debug("Attempting to assume AWS role", account_id=account_id, role_name=role_name, role_arn=role_arn, operation="assume_role")
            response = sts_client.assume_role(
                RoleArn=role_arn,
                RoleSessionName="AssumeRoleSession"
            )
            credentials = response['Credentials']
            logger.debug("Successfully assumed AWS role", account_id=account_id, role_name=role_name, operation="assume_role")

            return {
                'accessKeyId': credentials['AccessKeyId'],
                'secretAccessKey': credentials['SecretAccessKey'],
                'sessionToken': credentials['SessionToken'],
                'expiration': credentials['Expiration']
            }
        except Exception as e:
            logger.error("Failed to assume AWS role", account_id=account_id, role_name=role_name, role_arn=role_arn, operation="assume_role", error=str(e))
            raise Exception(f"Failed to assume role: {str(e)}")

    def get_aws_credentials(self, user_id):
        """Get AWS credentials for the specified user"""
        logger.debug("Getting AWS credentials for user", user_id=user_id, operation="get_aws_credentials")

        if user_id is None:
            logger.error("User ID is None, cannot get AWS credentials", operation="get_aws_credentials", error="missing_user_id")
            raise Exception("User ID is required to get AWS credentials")

        try:
            # Get the user's organization from the database using Django ORM
            logger.debug("Getting user and organization for user", user_id=user_id, operation="get_aws_credentials")
            user = User.objects.select_related('org').get(id=user_id)

            if not user.org.aws_account_id:
                logger.error("No AWS account ID found for user", user_id=user_id, operation="get_aws_credentials", error="no_aws_account_id")
                raise Exception("AWS account ID not found for this user/organization")

            aws_account_id = user.org.aws_account_id
            logger.debug("Found AWS account ID for user", user_id=user_id, aws_account_id=aws_account_id, operation="get_aws_credentials")

            # Assume the role in the AWS account
            return self.assume_role(aws_account_id, self.aws_organization_access_role)

        except User.DoesNotExist:
            logger.error("User not found", user_id=user_id, operation="get_aws_credentials", error="user_not_found")
            raise Exception("User not found")
        except Exception as e:
            logger.exception("Error getting AWS credentials", user_id=user_id, operation="get_aws_credentials", error=str(e))
            raise Exception(f"Error getting AWS credentials: {str(e)}")

aws_service = AWSService()
