import os
import requests
from api.utils.logger import LoggerSingleton

def _get_base_url():
    """Get ISSUER_BASE_URL with trailing slash removed"""
    base_url = os.getenv("ISSUER_BASE_URL", "")
    return base_url.rstrip("/")

def get_management_token():
    logger = LoggerSingleton.get_logger()
    try:
        issuer_base_url = _get_base_url()
        response = requests.post(
            f"{issuer_base_url}/oauth/token",
            json={
                "client_id": os.getenv("AUTH0_MANAGEMENT_CLIENT_ID"),
                "client_secret": os.getenv("AUTH0_MANAGEMENT_CLIENT_SECRET"),
                "audience": f"{issuer_base_url}/api/v2/",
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
        issuer_base_url = _get_base_url()
        response = requests.get(
            f"{issuer_base_url}/api/v2/users-by-email",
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
