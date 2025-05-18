import os
from sqlalchemy.orm import Session
from sqlalchemy import text
from .database import get_db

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
        
        db = next(get_db())
        try:
            # Get the user's organization from the database
            query = text("""
                SELECT o.azure_application_id, o.azure_client_secret, o.azure_subscription_id
                FROM organization o
                JOIN user u ON u.org_id = o.id
                WHERE u.id = :user_id
            """)
            result = db.execute(query, {"user_id": user_id}).fetchone()
            
            if not result:
                raise Exception("Azure credentials not found for this user/organization")
            
            # Return the Azure credentials
            return {
                "azureClientId": result[0],
                "azureClientSecret": result[1],
                "azureTenantId": self.azure_tenant_id,
                "azureSubscriptionId": result[2],
            }
            
        except Exception as e:
            raise Exception(f"Error getting Azure credentials: {str(e)}")
        finally:
            db.close()

azure_service = AzureService()