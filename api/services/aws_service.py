import os
import boto3
import traceback
from ..models import User, Organization
from ..utils.logger import LoggerSingleton

logger = LoggerSingleton.get_logger()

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
            response = sts_client.assume_role(
                RoleArn=role_arn,
                RoleSessionName="AssumeRoleSession"
            )
            credentials = response['Credentials']

            return {
                'accessKeyId': credentials['AccessKeyId'],
                'secretAccessKey': credentials['SecretAccessKey'],
                'sessionToken': credentials['SessionToken'],
                'expiration': credentials['Expiration']
            }
        except Exception as e:
            raise Exception(f"Failed to assume role: {str(e)}")

    def get_aws_credentials(self, user_id):
        """Get AWS credentials for the specified user"""
        logger.debug(f"Getting AWS credentials for user_id: {user_id}")

        if user_id is None:
            logger.error("User ID is None, cannot get AWS credentials")
            raise Exception("User ID is required to get AWS credentials")

        try:
            # Get the user's organization from the database using Django ORM
            logger.debug(f"Getting user and organization for user_id: {user_id}")
            user = User.objects.select_related('org').get(id=user_id)
            
            if not user.org.aws_account_id:
                logger.error(f"No AWS account ID found for user_id: {user_id}")
                raise Exception("AWS account ID not found for this user/organization")

            aws_account_id = user.org.aws_account_id
            logger.debug(f"Found AWS account ID: {aws_account_id}")

            # Assume the role in the AWS account
            return self.assume_role(aws_account_id, self.aws_organization_access_role)

        except User.DoesNotExist:
            logger.error(f"User not found: {user_id}")
            raise Exception("User not found")
        except Exception as e:
            logger.error(f"Error getting AWS credentials: {str(e)}")
            logger.error(f"Traceback: {traceback.format_exc()}")
            raise Exception(f"Error getting AWS credentials: {str(e)}")

aws_service = AWSService()