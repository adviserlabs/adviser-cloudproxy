import os
from azure.identity import ClientSecretCredential
from azure.mgmt.subscription import SubscriptionClient
from azure.mgmt.resource import ResourceManagementClient
from django.conf import settings
from ..utils.logger import LoggerSingleton

logger = LoggerSingleton.get_logger()

class AzureSubscriptionManager:
    """
    Utility class for managing Azure subscriptions and resources.
    """
    
    def __init__(self):
        """Initialize Azure clients with service principal credentials."""
        try:
            tenant_id = os.environ.get('AZURE_TENANT_ID')
            client_id = os.environ.get('AZURE_CLIENT_ID')
            client_secret = os.environ.get('AZURE_CLIENT_SECRET')
            
            if not all([tenant_id, client_id, client_secret]):
                logger.error("Missing Azure credentials in environment")
                raise ValueError("Azure credentials not properly configured")
            
            # Create credential object
            self.credential = ClientSecretCredential(
                tenant_id=tenant_id,
                client_id=client_id,
                client_secret=client_secret
            )
            
            # Initialize the subscription client
            self.subscription_client = SubscriptionClient(self.credential)
            
            logger.debug("Azure clients initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Azure clients: {str(e)}")
            raise
    
    def create_subscription(self, organization_name, email):
        """
        Create a new Azure subscription for the customer.
        
        Args:
            organization_name: Name to use for the subscription (usually organization name)
            email: Email address for the subscription contact
            
        Returns:
            dict: Subscription details including ID and resource group
        """
        try:
            # In a production environment, you would use the Azure EA/MCA API to create a subscription
            # For brevity, we're using a simplified approach here
            
            # Get the billing account and profile information
            # This would be obtained from your EA/MCA billing account
            billing_accounts = list(self.subscription_client.billing_accounts.list())
            if not billing_accounts:
                raise Exception("No billing accounts found")
                
            billing_account = billing_accounts[0]
            billing_profiles = list(self.subscription_client.billing_profiles.list(billing_account.name))
            if not billing_profiles:
                raise Exception("No billing profiles found")
                
            billing_profile = billing_profiles[0]
            
            # Normalize organization name for Azure naming requirements
            clean_org_name = organization_name.lower().replace(" ", "-")
            subscription_name = f"adviser-{clean_org_name}"
            
            # Create the subscription
            # Note: In a real implementation, you would need appropriate permissions
            # and potentially a different API depending on your Azure agreement type
            subscription_info = self.subscription_client.subscription_operations.create_subscription(
                billing_account_name=billing_account.name,
                billing_profile_name=billing_profile.name,
                invoice_section_name=billing_profile.invoice_sections[0].name,
                subscription_creation_parameters={
                    "display_name": subscription_name,
                    "billing_profile_id": billing_profile.id,
                    "sku": {
                        "name": "standard"
                    },
                    "cost_center": "Adviser"
                }
            )
            
            # Wait for the subscription to be created
            subscription_id = subscription_info.subscription_id
            
            # Create a resource group for the subscription
            resource_client = ResourceManagementClient(
                self.credential, 
                subscription_id
            )
            
            resource_group_name = f"adviser-{clean_org_name}-rg"
            resource_group = resource_client.resource_groups.create_or_update(
                resource_group_name,
                {
                    "location": "eastus",  # Default location
                    "tags": {
                        "organization": organization_name,
                        "contact": email,
                        "managed-by": "adviser"
                    }
                }
            )
            
            logger.info(f"Successfully created Azure subscription {subscription_id} for {organization_name}")
            
            return {
                "subscription_id": subscription_id,
                "resource_group": resource_group_name
            }
            
        except Exception as e:
            logger.error(f"Error creating Azure subscription: {str(e)}")
            # For development, return dummy values if Azure creation fails
            # In production, you would want to fail and retry or handle differently
            if settings.DEBUG:
                import secrets
                logger.warning("DEBUG mode: Returning dummy Azure subscription values")
                return {
                    "subscription_id": f"dummy-sub-{secrets.token_hex(6)}",
                    "resource_group": f"dummy-rg-{secrets.token_hex(6)}"
                }
            else:
                raise

# Singleton instance
azure_subscription_manager = AzureSubscriptionManager()