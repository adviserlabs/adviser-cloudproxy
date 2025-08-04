import os
from django.db import connection
from ..models import User, Organization

class AzureService:
    def __init__(self):
        # Check if Azure functionality is enabled
        self.is_azure_enabled = os.environ.get("ENABLE_AZURE", "False") != "False"
        self.azure_tenant_id = os.environ.get("AZURE_TENANT_ID", "mock-tenant-id")

    def get_azure_credentials(self, user_id):
        """Get Azure credentials for the specified user"""

        # If Azure is disabled, return mock credentials
        if not self.is_azure_enabled:
            return {
                "azureClientId": "mock-client-id",
                "azureClientSecret": "mock-client-secret",
                "azureTenantId": "mock-tenant-id",
                "azureSubscriptionId": "mock-subscription-id",
            }

        try:
            # Get the user's organization from the database using Django ORM
            user = User.objects.select_related('org').get(id=user_id)

            if not user.org.azure_application_id:
                raise Exception("Azure credentials not found for this user/organization")

            # Import logger at function level to avoid circular imports
            from ..utils.logger import get_structured_logger
            logger = get_structured_logger()

            # DEBUG: Log detailed user and organization info
            logger.debug("Azure credentials lookup - user details",
                        user_id=user_id,
                        retrieved_user_id=user.id,
                        user_email=getattr(user, 'email', 'N/A'),
                        org_id=user.org.id,
                        org_name=getattr(user.org, 'name', 'N/A'),
                        org_azure_subscription_id=user.org.azure_subscription_id,
                        subscription_id_type=type(user.org.azure_subscription_id).__name__,
                        operation="azure_credentials_lookup",
                        service="azure")

            # Check if the subscription ID is valid
            if not user.org.azure_subscription_id:
                logger.error("Azure subscription ID not found in database",
                           user_id=user_id,
                           org_id=user.org.id,
                           operation="azure_credentials_lookup",
                           service="azure")
                raise Exception("Azure subscription ID not found in database for this user/organization")

            # Return the Azure credentials
            credentials = {
                "azureClientId": user.org.azure_application_id,
                "azureClientSecret": user.org.azure_client_secret,
                "azureTenantId": self.azure_tenant_id,
                "azureSubscriptionId": user.org.azure_subscription_id,
            }

            # DEBUG: Log the final credentials being returned
            logger.debug("Azure credentials being returned",
                        user_id=user_id,
                        returned_subscription_id=credentials['azureSubscriptionId'],
                        returned_client_id=credentials['azureClientId'],
                        operation="azure_credentials_return",
                        service="azure")

            return credentials

        except User.DoesNotExist:
            raise Exception("User not found")
        except Exception as e:
            raise Exception(f"Error getting Azure credentials: {str(e)}")

azure_service = AzureService()