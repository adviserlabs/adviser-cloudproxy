import boto3
import os

from api.models import Organization
from api.utils.logger import StructuredLogger, get_structured_logger


class AWSService:
    def __init__(self):
        self.aws_organization_access_role = os.environ.get("AWS_ORGANIZATION_ACCESS_ROLE", "OrganizationAccountAccessRole")

    def get_role_arn(self, account_id, role):
        """Get AWS role ARN from account ID and role name"""
        return f"arn:aws:iam::{account_id}:role/{role}"

    def assume_role(self, logger: StructuredLogger, account_id, role_name):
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

    def get_credentials(self, logger: StructuredLogger, org: Organization):
        """Get AWS credentials for the specified organization"""
        logger.debug("Getting AWS credentials for organization", org_id=org.id, operation="get_aws_credentials")

        if not org.aws_account_id:
            logger.error("No AWS account ID found for organization", org_id=org.id, operation="get_aws_credentials", error="no_aws_account_id")
            raise Exception("AWS account ID not found for this organization")

        aws_account_id = org.aws_account_id
        logger.debug("Found AWS account ID for organization", org_id=org.id, aws_account_id=aws_account_id, operation="get_aws_credentials")

        # Assume the role in the AWS account
        return self.assume_role(logger, aws_account_id, self.aws_organization_access_role)

aws_service = AWSService()
