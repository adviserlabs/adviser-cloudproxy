import time

from api.models import Store
from api.utils.secret_utils import aws_secret_access_key_key, azure_client_secret_key, get_secret
from private_skypilot import sky
from .logger import get_structured_logger


def add_store_with_retries(storage: sky.Storage, storage_type, region):
    logger = get_structured_logger()
    max_retry = 5
    base_wait_time = 2  # Initial wait time in seconds

    # For Azure, authenticate using Azure CLI with service principal credentials
    if hasattr(storage_type, 'value') and storage_type.value == 'AZURE':
        try:
            import os
            import subprocess

            # Check if we have service principal credentials
            tenant_id = os.environ.get('AZURE_TENANT_ID')
            client_id = os.environ.get('AZURE_CLIENT_ID')
            client_secret = os.environ.get('AZURE_CLIENT_SECRET')
            subscription_id = os.environ.get('AZURE_SUBSCRIPTION_ID')

            if all([tenant_id, client_id, client_secret, subscription_id]):
                try:
                    # First, clear any corrupted Azure CLI cache
                    import pathlib
                    azure_dir = pathlib.Path.home() / '.azure'
                    msal_cache = azure_dir / 'msal_token_cache.json'
                    azure_profile = azure_dir / 'azureProfile.json'

                    # Remove corrupted cache files
                    for cache_file in [msal_cache, azure_profile]:
                        if cache_file.exists():
                            cache_file.unlink()
                            logger.info("Removed corrupted cache file", operation="azure_cache_cleanup", service="azure", cache_file=str(cache_file))

                    # Use Azure CLI with service principal authentication
                    login_cmd = [
                        'az', 'login', '--service-principal',
                        '-u', client_id,
                        '-p', client_secret,
                        '--tenant', tenant_id
                    ]

                    # Run the login command
                    result = subprocess.run(
                        login_cmd,
                        capture_output=True,
                        text=True,
                        timeout=30
                    )

                    if result.returncode == 0:
                        # Set the subscription
                        subscription_cmd = ['az', 'account', 'set', '-s', subscription_id]
                        sub_result = subprocess.run(
                            subscription_cmd,
                            capture_output=True,
                            text=True,
                            timeout=10
                        )

                        if sub_result.returncode == 0:
                            # Register the Microsoft.Storage resource provider
                            register_cmd = ['az', 'provider', 'register', '--namespace', 'Microsoft.Storage']
                            register_result = subprocess.run(
                                register_cmd,
                                capture_output=True,
                                text=True,
                                timeout=30
                            )

                            if register_result.returncode == 0:
                                logger.info("Successfully authenticated Azure CLI with service principal and registered Microsoft.Storage provider", operation="azure_auth", service="azure")

                                # For service principal authentication, we need to patch the role assignment
                                # to avoid the Microsoft Graph /me API call that doesn't work with app auth
                                try:
                                    # Import and patch all potential Azure modules that could call /me endpoint
                                    from private_skypilot.sky.adaptors import azure as sky_azure
                                    from private_skypilot.sky import cloud_stores

                                    # Monkey patch the assign_storage_account_iam_role function to skip role assignment
                                    # since service principals should already have the necessary permissions
                                    def patched_assign_role(*args, **kwargs):
                                        logger.info("Skipping storage account IAM role assignment for service principal authentication", operation="azure_role_assignment", service="azure")
                                        logger.debug("assign_storage_account_iam_role called", operation="azure_role_assignment", service="azure", args=str(args), kwargs=str(kwargs))
                                        return  # No-op for service principal

                                    # Apply patch to both the module and any cached references
                                    sky_azure.assign_storage_account_iam_role = patched_assign_role

                                    # Also try to patch it in cloud_stores module if imported
                                    if hasattr(cloud_stores, 'azure'):
                                        if hasattr(cloud_stores.azure, 'assign_storage_account_iam_role'):
                                            cloud_stores.azure.assign_storage_account_iam_role = patched_assign_role
                                            logger.info("Also patched cloud_stores.azure.assign_storage_account_iam_role", operation="azure_patch", service="azure")

                                    logger.info("Patched Azure role assignment to work with service principal authentication", operation="azure_patch", service="azure")

                                except ImportError as ie:
                                    logger.warning("Failed to import SkyPilot Azure module for patching", operation="azure_patch", service="azure", error=str(ie))
                                except Exception as pe:
                                    logger.warning("Failed to patch Azure role assignment", operation="azure_patch", service="azure", error=str(pe))
                            else:
                                logger.error("Failed to register Microsoft.Storage provider", operation="azure_provider_registration", service="azure", error=register_result.stderr)
                                logger.warning("Azure CLI authenticated but setup incomplete due to insufficient permissions", operation="azure_auth", service="azure")
                        else:
                            logger.warning("Failed to set Azure subscription", operation="azure_subscription_set", service="azure", error=sub_result.stderr)
                    else:
                        logger.warning("Azure CLI login failed", operation="azure_login", service="azure", error=result.stderr)

                except subprocess.TimeoutExpired:
                    logger.warning("Azure CLI login timed out", operation="azure_login", service="azure")
                except Exception as e:
                    logger.warning("Failed to run Azure CLI login", operation="azure_login", service="azure", error=str(e))
            else:
                logger.warning("Azure service principal credentials not found in environment", operation="azure_creds_check", service="azure")

        except Exception as e:
            logger.warning("Failed to setup Azure CLI authentication", operation="azure_setup", service="azure", error=str(e))

    # Construct storage before adding store (required in recent SkyPilot versions)
    try:
        storage.construct()
    except Exception as e:
        logger.error("Failed to construct storage", operation="storage_construct", service="storage", error=str(e))
        raise

    for i in range(max_retry):
        try:
            storage.add_store(storage_type, region=region)  # Transfers data from local to cloud storage
            break  # Exit loop if successful
        except Exception as e:
            wait_time = base_wait_time * (2 ** i)  # Exponential backoff
            logger.debug("Storage add_store attempt failed", operation="storage_add_store", service="storage", attempt=i + 1, error=str(e), wait_time=wait_time)

            if i < max_retry - 1:  # Ensure wait only happens if there are retries left
                time.sleep(wait_time)
            else:
                logger.error("Max retries reached for storage add_store", operation="storage_add_store", service="storage", max_retries=max_retry, error=str(e))
                raise e  # Re-raise the last exception

def lookup_stores(org_id: str, comma_delimited_names: str) -> str:
    stores: list[str] = []
    if comma_delimited_names:
        for name in comma_delimited_names.split(','):
            # Already a URL, nothing to look up
            if name.startswith("https://") or name.startswith("s3://"):
                stores.append(name)
                continue

            try:
                store = Store.objects.get(org_id=org_id, name=name)
                stores.append(to_string(store))
            except Store.DoesNotExist:
                raise Exception(f"Could not find store {name}")

    global_stores = Store.objects.filter(org_id=org_id, is_global=True)
    if global_stores:
        for store in global_stores:
            stores.append(to_string(store))

    return ",".join(stores)

def to_string(store: Store) -> str:
    if store.aws_access_key_id:
        aws_secret_access_key = get_secret(aws_secret_access_key_key(str(store.org_id), str(store.name)))
        return f"PWD={store.name} AWS_ACCESS_KEY_ID={store.aws_access_key_id} AWS_SECRET_ACCESS_KEY={aws_secret_access_key} {store.url}"
    elif store.azure_client_id and store.azure_tenant_id:
        azure_client_secret = get_secret(azure_client_secret_key(str(store.org_id), str(store.name)))
        return f"PWD={store.name} AZURE_CLIENT_ID={store.azure_client_id} AZURE_CLIENT_SECRET={azure_client_secret} AZURE_TENANT_ID={store.azure_tenant_id} {store.url}"
    else:
        return f"PWD={store.name} {store.url}"
