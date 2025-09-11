import os
import secrets
import time
import uuid
import requests
from azure.identity import ClientSecretCredential, DefaultAzureCredential
from azure.mgmt.subscription import SubscriptionClient
from azure.mgmt.resource import ResourceManagementClient
from azure.mgmt.billing import BillingManagementClient
from azure.mgmt.authorization import AuthorizationManagementClient
from django.conf import settings
from ..utils.logger import get_structured_logger

logger = get_structured_logger()

def sanitize_azure_name(name):
    """
    Sanitize a name for Azure resource naming.
    Azure resource names can only contain: letters, digits, '-', '.', '(', ')' or '_'
    """
    import re
    # Replace invalid characters with hyphens
    clean_name = re.sub(r"[^a-zA-Z0-9\-\.\(\)_]", "-", name.lower())
    # Remove consecutive hyphens and strip leading/trailing hyphens
    clean_name = re.sub(r"-+", "-", clean_name).strip("-")
    return clean_name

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
                logger.error("Missing Azure credentials in environment", operation="azure_init", service="azure")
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
                logger.warning("AZURE_SUBSCRIPTION_ID not set, using default subscription ID", operation="azure_init", service="azure")
                subscription_id = "00000000-0000-0000-0000-000000000000"

            # Initialize the clients
            self.subscription_client = SubscriptionClient(self.credential)
            self.billing_client = BillingManagementClient(self.credential, subscription_id=subscription_id)

            logger.debug("Azure clients initialized successfully", operation="azure_init", service="azure")
        except Exception as e:
            logger.error("Failed to initialize Azure clients", operation="azure_init", service="azure", error=str(e))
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
                logger.info("Azure is disabled. Returning mock subscription ID", operation="azure_subscription_create", service="azure")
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
                logger.error("Failed to get billing accounts", operation="azure_billing_accounts", service="azure", status_code=response.status_code, response=response.text)
                raise Exception(f"Failed to get billing accounts: {response.status_code}")

            billing_accounts = response.json()
            if not billing_accounts.get('value') or len(billing_accounts['value']) == 0:
                raise Exception("No billing accounts found")

            billing_account = billing_accounts['value'][0]
            logger.debug("Using billing account", operation="azure_billing_accounts", service="azure", billing_account=billing_account['name'])

            # 2. Get billing profiles
            billing_profiles_url = f"https://management.azure.com/providers/Microsoft.Billing/billingaccounts/{billing_account['name']}/billingprofiles/?api-version=2020-05-01"
            response = requests.get(billing_profiles_url, headers=headers)

            if response.status_code != 200:
                logger.error("Failed to get billing profiles", operation="azure_billing_profiles", service="azure", status_code=response.status_code, response=response.text)
                raise Exception(f"Failed to get billing profiles: {response.status_code}")

            billing_profiles = response.json()
            if not billing_profiles.get('value') or len(billing_profiles['value']) == 0:
                raise Exception("No billing profiles found")

            billing_profile = billing_profiles['value'][0]
            logger.debug("Using billing profile", operation="azure_billing_profiles", service="azure", billing_profile=billing_profile['name'])

            # 3. Get invoice sections
            invoice_sections_url = f"https://management.azure.com{billing_profile['id']}/invoicesections?api-version=2020-05-01"
            response = requests.get(invoice_sections_url, headers=headers)

            if response.status_code != 200:
                logger.error("Failed to get invoice sections", operation="azure_invoice_sections", service="azure", status_code=response.status_code, response=response.text)
                raise Exception(f"Failed to get invoice sections: {response.status_code}")

            invoice_sections = response.json()
            if not invoice_sections.get('value') or len(invoice_sections['value']) == 0:
                raise Exception("No invoice sections found")

            invoice_section = invoice_sections['value'][0]
            logger.debug("Using invoice section", operation="azure_invoice_sections", service="azure", invoice_section=invoice_section['name'])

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
                logger.error("Failed to create subscription", operation="azure_subscription_create", service="azure", status_code=response.status_code, response=response.text)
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
                    logger.debug("Polling subscription creation status", operation="azure_subscription_create", service="azure")
                    status_response = requests.get(status_url, headers=headers)

                    if status_response.status_code == 200:
                        subscription_result = status_response.json()
                        logger.info("Subscription created successfully", operation="azure_subscription_create", service="azure", subscription_result=str(subscription_result))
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

            logger.info("Successfully created Azure subscription", operation="azure_subscription_create", service="azure", subscription_id=subscription_id)

            # 5. Create a resource group for the new subscription
            # Wait a bit for the subscription to be ready for resource group creation
            time.sleep(10)

            # Clean org name for resource group naming
            clean_org_name = sanitize_azure_name(organization_name)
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
                logger.info("Created resource group", operation="azure_resource_group_create", service="azure", resource_group_name=resource_group.name)
            except Exception as e:
                logger.error("Failed to create resource group", operation="azure_resource_group_create", service="azure", error=str(e))
                # Continue with the subscription ID even if resource group creation fails
                resource_group_name = ""

            return {
                "subscription_id": subscription_id,
                "resource_group": resource_group_name
            }

        except Exception as e:
            logger.error("Error creating Azure subscription", operation="azure_subscription_create", service="azure", error=str(e))
            raise

    def create_azure_application(self, org_name, subscription_id):
        """
        Create an Azure application

        Args:
            org_name: Organization name
            subscription_id: Azure subscription ID

        Returns:
            dict: Azure application details or mock details if Azure is disabled
        """
        # Check if Azure is disabled
        is_azure_enabled = os.environ.get("ENABLE_AZURE", "True").lower() == "true"
        if not is_azure_enabled:
            logger.info("Azure is disabled. Returning mock application details", operation="azure_app_create", service="azure")
            mock_app_id = f"mock-app-{uuid.uuid4()}"
            mock_principal_id = f"mock-principal-{uuid.uuid4()}"
            mock_secret = f"mock-secret-{uuid.uuid4()}"
            mock_role_id = f"mock-role-{uuid.uuid4()}"

            return {
                "azure_application_id": mock_app_id,
                "azure_service_principal_id": mock_principal_id,
                "azure_client_secret": mock_secret,
                "azure_role_assignment_id": mock_role_id
            }

        if not subscription_id:
            raise Exception("Azure subscription ID not found")

        try:
            # Initialize credential
            credential = ClientSecretCredential(
                os.environ.get("AZURE_TENANT_ID"),
                os.environ.get("AZURE_CLIENT_ID"),
                os.environ.get("AZURE_CLIENT_SECRET")
            )

            # Check if subscription is enabled
            subscription_client = SubscriptionClient(credential)
            subscription_details = subscription_client.subscriptions.get(subscription_id)
            if not subscription_details or subscription_details.state != "Enabled":
                raise Exception("Subscription is not enabled yet. Please try again later")

            # Get token for Microsoft Graph API
            token = credential.get_token("https://graph.microsoft.com/.default")
            logger.info("Got token for Graph API", operation="azure_app_create", service="azure", token_prefix=token.token[:10])

            # Create an Application
            headers = {
                "Authorization": f"Bearer {token.token}",
                "Content-Type": "application/json"
            }

            # Create Application
            create_app_url = "https://graph.microsoft.com/beta/applications"
            create_app_data = {
                "displayName": f"application-{org_name}"
            }

            create_app_response = requests.post(
                create_app_url,
                json=create_app_data,
                headers=headers
            )

            if create_app_response.status_code != 201:
                logger.error("Failed to create application", operation="azure_app_create", service="azure", status_code=create_app_response.status_code, response=create_app_response.text)
                raise Exception("Failed to create Azure application")

            create_app_data = create_app_response.json()
            logger.info("Created application", operation="azure_app_create", service="azure", app_data=str(create_app_data))

            # Create a Service Principal for the Application
            create_sp_url = "https://graph.microsoft.com/beta/servicePrincipals"
            create_sp_data = {
                "appId": create_app_data["appId"]
            }

            create_sp_response = requests.post(
                create_sp_url,
                json=create_sp_data,
                headers=headers
            )

            if create_sp_response.status_code != 201:
                logger.error("Failed to create service principal", operation="azure_service_principal_create", service="azure", status_code=create_sp_response.status_code, response=create_sp_response.text)
                raise Exception("Failed to create Azure service principal")

            create_sp_data = create_sp_response.json()
            logger.info("Created service principal", operation="azure_service_principal_create", service="azure", sp_data=str(create_sp_data))

            # Add a Client Secret to the Application
            add_password_url = f"https://graph.microsoft.com/beta/applications/{create_app_data['id']}/addPassword"
            add_password_data = {
                "displayName": f"password-{org_name}"
            }

            add_password_response = requests.post(
                add_password_url,
                json=add_password_data,
                headers=headers
            )

            if add_password_response.status_code != 200:
                logger.error("Failed to add password", operation="azure_password_add", service="azure", status_code=add_password_response.status_code, response=add_password_response.text)
                raise Exception("Failed to add password to Azure application")

            add_password_data = add_password_response.json()
            logger.info("Added password", operation="azure_password_add", service="azure", password_data=str(add_password_data))

            # Get service principal object ID and app ID
            object_id = create_sp_data["id"]
            app_id = create_app_data["appId"]

            # Role IDs for Owner and Storage Contributor
            owner_role_id = "8e3af657-a8ff-443c-a75c-2fe8c4bcb635"
            storage_contributor_role_id = "ba92f5b4-2d11-453d-a403-e96b0029c9fe"

            # Use DefaultAzureCredential for role assignments
            default_credential = DefaultAzureCredential()

            # Create Owner role assignment
            owner_role_assignment = self.create_azure_role_assignment(
                object_id,
                subscription_id,
                owner_role_id,
                default_credential
            )

            # Create Storage Contributor role assignment (ignore errors)
            try:
                self.create_azure_role_assignment(
                    object_id,
                    subscription_id,
                    storage_contributor_role_id,
                    default_credential
                )
            except Exception as e:
                logger.error("Failed to create Storage Contributor role assignment", operation="azure_role_assignment", service="azure", error=str(e))
                # Continue even if this fails

            return {
                "azure_application_id": create_app_data["appId"],
                "azure_service_principal_id": create_sp_data["id"],
                "azure_client_secret": add_password_data["secretText"],
                "azure_role_assignment_id": owner_role_assignment["name"]
            }

        except Exception as e:
            logger.error("Error creating Azure application", operation="azure_app_create", service="azure", error=str(e))
            raise

    def create_azure_role_assignment(self, object_id, subscription_id, role_id, credential):
        """
        Create an Azure role assignment

        Args:
            object_id: Service principal object ID
            subscription_id: Azure subscription ID
            role_id: Role definition ID (e.g. Owner, Contributor)
            credential: Azure credential object

        Returns:
            dict: Role assignment details
        """
        # Check if Azure is disabled
        is_azure_enabled = os.environ.get("ENABLE_AZURE", "True").lower() == "true"
        if not is_azure_enabled:
            logger.info("Azure is disabled. Returning mock role assignment", operation="azure_role_assignment", service="azure")
            return {
                "name": f"mock-role-assignment-{uuid.uuid4()}",
                "id": f"mock-id-{uuid.uuid4()}",
                "type": "Microsoft.Authorization/roleAssignments"
            }

        try:
            # Define scope and parameters
            scope = f"subscriptions/{subscription_id}"
            role_assignment_name = str(uuid.uuid4())
            parameters = {
                "properties": {
                    "principalId": object_id,
                    "principalType": "ServicePrincipal",
                    "roleDefinitionId": f"/subscriptions/{subscription_id}/providers/Microsoft.Authorization/roleDefinitions/{role_id}"
                }
            }

            # Create authorization client
            auth_client = AuthorizationManagementClient(credential, subscription_id)

            # Create role assignment
            role_assignment_result = auth_client.role_assignments.create(
                scope=scope,
                role_assignment_name=role_assignment_name,
                parameters=parameters
            )

            logger.info("Role assignment result", operation="azure_role_assignment", service="azure", role_assignment_result=str(role_assignment_result))

            # Convert response to dictionary for consistent return format
            return {
                "name": role_assignment_result.name,
                "id": role_assignment_result.id,
                "type": role_assignment_result.type
            }

        except Exception as e:
            logger.error("Error creating Azure role assignment", operation="azure_role_assignment", service="azure", error=str(e))
            raise Exception(f"Failed to create role assignment: {str(e)}")

    def register_subscription_with_resource(self, subscription_id, namespace):
        """
        Register an Azure subscription with a resource provider

        Args:
            subscription_id: Azure subscription ID
            namespace: Resource provider namespace (e.g. Microsoft.Storage)

        Returns:
            None
        """
        # Check if Azure is disabled
        is_azure_enabled = os.environ.get("ENABLE_AZURE", "True").lower() == "true"
        if not is_azure_enabled:
            logger.info("Azure is disabled. Not registering subscription", operation="azure_resource_provider_register", service="azure")
            return

        try:
            # Get token for Azure Management API
            token = self.credential.get_token("https://management.azure.com/.default")

            # Set up headers
            headers = {
                "Authorization": f"Bearer {token.token}",
                "Content-Type": "application/json"
            }

            # Register subscription with resource provider
            registration_url = f"https://management.azure.com/subscriptions/{subscription_id}/providers/{namespace}/register?api-version=2021-04-01"

            response = requests.post(registration_url, json={}, headers=headers)

            if response.status_code not in [200, 201, 202]:
                logger.error("Failed to register subscription with resource provider", operation="azure_resource_provider_register", service="azure", status_code=response.status_code, response=response.text)
                raise Exception(f"Failed to register subscription with {namespace}")

            registration_data = response.json()
            logger.info("Registration response", operation="azure_resource_provider_register", service="azure", registration_data=str(registration_data))

        except Exception as e:
            logger.error("Error registering subscription with resource provider", operation="azure_resource_provider_register", service="azure", error=str(e))
            raise

# Singleton instance
azure_subscription_manager = AzureSubscriptionManager()
