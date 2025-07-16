import os
import requests
from django.conf import settings
from api.utils.logger import get_structured_logger

def get_management_token():
    logger = get_structured_logger()
    try:
        response = requests.post(
            f"{settings.AUTH0_ISSUER}/oauth/token",
            json={
                "client_id": os.getenv("AUTH0_MANAGEMENT_CLIENT_ID"),
                "client_secret": os.getenv("AUTH0_MANAGEMENT_CLIENT_SECRET"),
                "audience": f"{settings.AUTH0_ISSUER}/api/v2/",
                "grant_type": "client_credentials"
            },
            headers={"content-type": "application/json"}
        )
        response.raise_for_status()
        return response.json()["access_token"]
    except Exception as e:
        logger.error("Failed to get management token", operation="auth0_token_get", service="auth0", error=str(e))
        raise

def get_user_by_email(email, token):
    logger = get_structured_logger()
    try:
        response = requests.get(
            f"{settings.AUTH0_ISSUER}/api/v2/users-by-email",
            headers={"authorization": f"Bearer {token}"},
            params={"email": email}
        )
        response.raise_for_status()
        users = response.json()
        if not users:
            raise ValueError("User not found")
        return users[0]
    except Exception as e:
        logger.error("Failed to get user by email", operation="auth0_user_get", service="auth0", email=email, error=str(e))
        raise
