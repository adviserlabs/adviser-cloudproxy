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
        import uuid
        import requests  # Using requests directly to follow the TypeScript implementation closely
        
        try:
            # Check if Azure is disabled
            is_azure_enabled = os.environ.get("ENABLE_AZURE", "True").lower() == "true"
            if not is_azure_enabled:
                logger.info("Azure is disabled. Returning mock subscription ID")
                mock_subscription_id = f"mock-subscription-{uuid.uuid4()}"
                return {
                    "subscription_id": mock_subscription_id,
                    "resource_group": "mock-resource-group"
                }
            
            # Get access token for Azure Management API
            # The existing credential is already set up to get tokens
            scope = "https://management.azure.com/.default"
            token = self.credential.get_token(scope)
            
            # Set up authorization header with the token
            headers = {
                "Authorization": f"Bearer {token.token}",
                "Content-Type": "application/json"
            }
            
            # 1. Get billing accounts
            billing_accounts_url = "https://management.azure.com/providers/Microsoft.Billing/billingaccounts/?api-version=2020-05-01"
            response = requests.get(billing_accounts_url, headers=headers)
            
            if response.status_code != 200:
                logger.error(f"Failed to get billing accounts: {response.status_code} - {response.text}")
                raise Exception(f"Failed to get billing accounts: {response.status_code}")
                
            billing_accounts = response.json()
            if not billing_accounts.get('value') or len(billing_accounts['value']) == 0:
                raise Exception("No billing accounts found")
                
            billing_account = billing_accounts['value'][0]
            logger.debug(f"Using billing account: {billing_account['name']}")
            
            # 2. Get billing profiles
            billing_profiles_url = f"https://management.azure.com/providers/Microsoft.Billing/billingaccounts/{billing_account['name']}/billingprofiles/?api-version=2020-05-01"
            response = requests.get(billing_profiles_url, headers=headers)
            
            if response.status_code != 200:
                logger.error(f"Failed to get billing profiles: {response.status_code} - {response.text}")
                raise Exception(f"Failed to get billing profiles: {response.status_code}")
                
            billing_profiles = response.json()
            if not billing_profiles.get('value') or len(billing_profiles['value']) == 0:
                raise Exception("No billing profiles found")
                
            billing_profile = billing_profiles['value'][0]
            logger.debug(f"Using billing profile: {billing_profile['name']}")
            
            # 3. Get invoice sections
            invoice_sections_url = f"https://management.azure.com{billing_profile['id']}/invoicesections?api-version=2020-05-01"
            response = requests.get(invoice_sections_url, headers=headers)
            
            if response.status_code != 200:
                logger.error(f"Failed to get invoice sections: {response.status_code} - {response.text}")
                raise Exception(f"Failed to get invoice sections: {response.status_code}")
                
            invoice_sections = response.json()
            if not invoice_sections.get('value') or len(invoice_sections['value']) == 0:
                raise Exception("No invoice sections found")
                
            invoice_section = invoice_sections['value'][0]
            logger.debug(f"Using invoice section: {invoice_section['name']}")
            
            # 4. Create subscription
            alias_id = str(uuid.uuid4())
            create_subscription_url = f"https://management.azure.com/providers/Microsoft.Subscription/aliases/{alias_id}?api-version=2021-10-01"
            
            subscription_data = {
                "properties": {
                    "billingScope": invoice_section['id'],
                    "displayName": organization_name,
                    "workload": "Production"
                }
            }
            
            response = requests.put(create_subscription_url, json=subscription_data, headers=headers)
            
            if response.status_code not in [200, 201, 202]:
                logger.error(f"Failed to create subscription: {response.status_code} - {response.text}")
                raise Exception(f"Failed to create subscription: {response.status_code}")
                
            # The subscription creation is asynchronous
            # We may need to poll for completion
            if response.status_code == 202:
                # Get the URL to check status from the Location header
                status_url = response.headers.get('Location')
                if not status_url:
                    raise Exception("No status URL in response")
                    
                # Poll for completion
                for _ in range(10):  # Try for a reasonable number of times
                    logger.debug(f"Polling subscription creation status")
                    status_response = requests.get(status_url, headers=headers)
                    
                    if status_response.status_code == 200:
                        subscription_result = status_response.json()
                        logger.info(f"Subscription created: {subscription_result}")
                        break
                        
                    # Not complete yet, wait a bit
                    time.sleep(5)
                else:
                    # If we get here, we've timed out waiting for the subscription
                    raise Exception("Subscription creation timed out")
            else:
                # If we got a 200 or 201, we can use the response directly
                subscription_result = response.json()
            
            # Extract the subscription ID from the result
            subscription_id = subscription_result.get('properties', {}).get('subscriptionId')
            if not subscription_id:
                raise Exception("No subscription ID in response")
                
            logger.info(f"Successfully created Azure subscription: {subscription_id}")
            
            # 5. Create a resource group for the new subscription
            # Wait a bit for the subscription to be ready for resource group creation
            time.sleep(10)
            
            # Clean org name for resource group naming
            clean_org_name = organization_name.lower().replace(" ", "-")
            resource_group_name = f"adviser-{clean_org_name}-rg"
            
            # Create the resource management client for the new subscription
            resource_client = ResourceManagementClient(self.credential, subscription_id)
            
            # Create the resource group
            try:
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
                logger.info(f"Created resource group: {resource_group.name}")
            except Exception as e:
                logger.error(f"Failed to create resource group: {str(e)}")
                # Continue with the subscription ID even if resource group creation fails
                resource_group_name = ""
            
            return {
                "subscription_id": subscription_id,
                "resource_group": resource_group_name
            }
            
        except Exception as e:
            logger.error(f"Error creating Azure subscription: {str(e)}")
            raise

# Singleton instance
azure_subscription_manager = AzureSubscriptionManager()
