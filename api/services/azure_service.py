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

            # Return the Azure credentials
            return {
                "azureClientId": user.org.azure_application_id,
                "azureClientSecret": user.org.azure_client_secret,
                "azureTenantId": self.azure_tenant_id,
                "azureSubscriptionId": user.org.azure_subscription_id,
            }

        except User.DoesNotExist:
            raise Exception("User not found")
        except Exception as e:
            raise Exception(f"Error getting Azure credentials: {str(e)}")

azure_service = AzureService()