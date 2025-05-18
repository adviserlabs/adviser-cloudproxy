import os
import secrets
import time
from azure.identity import ClientSecretCredential
from azure.mgmt.subscription import SubscriptionClient
from azure.mgmt.resource import ResourceManagementClient
from azure.mgmt.billing import BillingManagementClient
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
            
            # Get the subscription ID from environment
            subscription_id = os.environ.get('AZURE_SUBSCRIPTION_ID')
            if not subscription_id:
                logger.warning("AZURE_SUBSCRIPTION_ID not set, using default subscription ID")
                subscription_id = "00000000-0000-0000-0000-000000000000"
            
            # Initialize the clients
            self.subscription_client = SubscriptionClient(self.credential)
            self.billing_client = BillingManagementClient(self.credential, subscription_id=subscription_id)
            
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
            
            # Get billing accounts using the billing client
            billing_accounts = list(self.billing_client.billing_accounts.list())
            if not billing_accounts:
                raise Exception("No billing accounts found - the service principal needs Billing Administrator role")
            
            # Get the first billing account
            billing_account = billing_accounts[0]
            logger.debug(f"Using billing account: {billing_account.name}")
            
            # Get billing profiles for the account
            billing_profiles = list(self.billing_client.billing_profiles.list(billing_account.name))
            if not billing_profiles:
                raise Exception("No billing profiles found in the billing account")
            
            # Get the first billing profile
            billing_profile = billing_profiles[0]
            logger.debug(f"Using billing profile: {billing_profile.name}")
            
            # Get invoice sections
            invoice_sections = list(self.billing_client.invoice_sections.list_by_billing_profile(
                billing_account.name, 
                billing_profile.name
            ))
            if not invoice_sections:
                raise Exception("No invoice sections found in the billing profile")
            
            # Get the first invoice section
            invoice_section = invoice_sections[0]
            logger.debug(f"Using invoice section: {invoice_section.name}")
            
            # Normalize organization name for Azure naming requirements
            clean_org_name = organization_name.lower().replace(" ", "-")
            subscription_name = f"adviser-{clean_org_name}"
            
            # Create a new subscription enrollment
            enrollment_response = self.billing_client.subscription_operations.create_subscription(
                billing_account_name=billing_account.name,
                billing_profile_name=billing_profile.name,
                invoice_section_name=invoice_section.name,
                body={
                    "displayName": subscription_name,
                    "skuId": "0001", # Standard subscription
                    "costCenter": "Adviser",
                    "owner": {
                        "objectId": os.environ.get('AZURE_TENANT_ID', ''),  # Use tenant ID as the owner
                    }
                }
            )
            
            # The subscription creation is asynchronous, so we need to wait for it to complete
            # For EA/MCA subscriptions, the API returns the subscription ID directly
            subscription_id = enrollment_response.subscription_id
            
            # Wait a bit for the subscription to be ready
            logger.info(f"Azure subscription creation initiated with ID: {subscription_id}")
            time.sleep(30)  # Wait for subscription to be registered
            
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
            
            # Return both subscription_id and resource_group for future use
            return {
                "subscription_id": subscription_id,
                "resource_group": resource_group_name  # Keep this for future use by other components
            }
            
        except Exception as e:
            logger.error(f"Error creating Azure subscription: {str(e)}")
            raise

# Singleton instance
azure_subscription_manager = AzureSubscriptionManager()