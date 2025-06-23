import os
import requests
from django.conf import settings
from api.utils.logger import LoggerSingleton

def get_management_token():
    logger = LoggerSingleton.get_logger()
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
        logger.error(f"Failed to get management token: {e}")
        raise

def get_user_by_email(email, token):
    logger = LoggerSingleton.get_logger()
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
        logger.error(f"Failed to get user by email: {e}")
        raise
