import os
from ..models import Organization

class AzureService:
    def __init__(self):
        # Check if Azure functionality is enabled
        self.is_azure_enabled = os.environ.get("ENABLE_AZURE", "False") != "False"
        self.azure_tenant_id = os.environ.get("AZURE_TENANT_ID", "mock-tenant-id")

    def get_azure_credentials(self, org: Organization):
        """Get Azure credentials for the specified user"""

        # If Azure is disabled, return mock credentials
        if not self.is_azure_enabled:
            return {
                "azureClientId": "mock-client-id",
                "azureClientSecret": "mock-client-secret",
                "azureTenantId": "mock-tenant-id",
                "azureSubscriptionId": "mock-subscription-id",
            }

        # Import logger at function level to avoid circular imports
        from ..utils.logger import get_structured_logger
        logger = get_structured_logger()

        # DEBUG: Log detailed organization info
        logger.debug("Azure credentials lookup - org details",
                    org_id=org.id,
                    org_azure_subscription_id=org.azure_subscription_id,
                    org_azure_subscription_id_type=type(org.azure_subscription_id).__name__,
                    operation="azure_credentials_lookup",
                    service="azure")

        # Check if the subscription ID is valid
        if not org.azure_subscription_id:
            logger.error("Azure subscription ID not found in database",
                        org_id=org.id,
                        operation="azure_credentials_lookup",
                        service="azure")
            raise Exception("Azure subscription ID not found in database for this organization")

        # Return the Azure credentials
        credentials = {
            "azureClientId": org.azure_application_id,
            "azureClientSecret": org.azure_client_secret,
            "azureTenantId": self.azure_tenant_id,
            "azureSubscriptionId": org.azure_subscription_id,
        }

        # DEBUG: Log the final credentials being returned
        logger.debug("Azure credentials being returned",
                    org_id=org.id,
                    azure_subscription_id=credentials['azureSubscriptionId'],
                    azure_client_id=credentials['azureClientId'],
                    azure_tenant_id=credentials['azureTenantId'],
                    operation="azure_credentials_return",
                    service="azure")

        return credentials

azure_service = AzureService()
