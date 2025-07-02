import time
from .logger import LoggerSingleton

def add_store_with_retries(storage, storage_type, region=None):
    logger = LoggerSingleton.get_logger()
    max_retry = 7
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
                            logger.info(f"Removed corrupted cache file: {cache_file}")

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
                                logger.info("Successfully authenticated Azure CLI with service principal and registered Microsoft.Storage provider")

                                # For service principal authentication, we need to patch the role assignment
                                # to avoid the Microsoft Graph /me API call that doesn't work with app auth
                                try:
                                    # Import and patch all potential Azure modules that could call /me endpoint
                                    from private_skypilot.sky.adaptors import azure as sky_azure
                                    from private_skypilot.sky import cloud_stores

                                    # Monkey patch the assign_storage_account_iam_role function to skip role assignment
                                    # since service principals should already have the necessary permissions
                                    original_assign_role = sky_azure.assign_storage_account_iam_role

                                    def patched_assign_role(*args, **kwargs):
                                        logger.info("DEBUG: Skipping storage account IAM role assignment for service principal authentication")
                                        logger.info(f"DEBUG: assign_storage_account_iam_role called with args={args}, kwargs={kwargs}")
                                        return  # No-op for service principal

                                    # Apply patch to both the module and any cached references
                                    sky_azure.assign_storage_account_iam_role = patched_assign_role

                                    # Also try to patch it in cloud_stores module if imported
                                    if hasattr(cloud_stores, 'azure'):
                                        if hasattr(cloud_stores.azure, 'assign_storage_account_iam_role'):
                                            cloud_stores.azure.assign_storage_account_iam_role = patched_assign_role
                                            logger.info("DEBUG: Also patched cloud_stores.azure.assign_storage_account_iam_role")

                                    logger.info("Patched Azure role assignment to work with service principal authentication")

                                except ImportError as ie:
                                    logger.warning(f"Failed to import SkyPilot Azure module for patching: {str(ie)}")
                                except Exception as pe:
                                    logger.warning(f"Failed to patch Azure role assignment: {str(pe)}")
                            else:
                                logger.warning(f"Failed to register Microsoft.Storage provider: {register_result.stderr}")
                                logger.info("Successfully authenticated Azure CLI with service principal")
                        else:
                            logger.warning(f"Failed to set Azure subscription: {sub_result.stderr}")
                    else:
                        logger.warning(f"Azure CLI login failed: {result.stderr}")

                except subprocess.TimeoutExpired:
                    logger.warning("Azure CLI login timed out")
                except Exception as e:
                    logger.warning(f"Failed to run Azure CLI login: {str(e)}")
            else:
                logger.warning("Azure service principal credentials not found in environment")

        except Exception as e:
            logger.warning(f"Failed to setup Azure CLI authentication: {str(e)}")

    # Construct storage before adding store (required in recent SkyPilot versions)
    try:
        storage.construct()
    except Exception as e:
        logger.error(f"Failed to construct storage: {str(e)}")
        raise

    for i in range(max_retry):
        try:
            storage.add_store(storage_type, region=region)  # Transfers data from local to cloud storage
            break  # Exit loop if successful
        except Exception as e:
            wait_time = base_wait_time * (2 ** i)  # Exponential backoff
            logger.debug(f"Attempt {i + 1} failed: {str(e)}. Retrying in {wait_time} seconds...")

            if i < max_retry - 1:  # Ensure wait only happens if there are retries left
                time.sleep(wait_time)
            else:
                logger.error("Max retries reached. Exiting.")
                raise e  # Re-raise the last exception
