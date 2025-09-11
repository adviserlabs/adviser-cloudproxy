"""Startup utilities for Django application initialization."""

import os
import subprocess
from .logger import get_structured_logger


def ensure_azure_authentication():
    """Ensure Azure CLI is authenticated at Django startup for Skypilot API server."""
    logger = get_structured_logger()

    logger.debug("Starting Azure authentication process at startup",
                operation="azure_startup_auth",
                service="azure")

    try:
        # Check if we have service principal credentials
        tenant_id = os.environ.get('AZURE_TENANT_ID')
        client_id = os.environ.get('AZURE_CLIENT_ID')
        client_secret = os.environ.get('AZURE_CLIENT_SECRET')
        subscription_id = os.environ.get('AZURE_SUBSCRIPTION_ID')

        logger.debug("Environment variables check",
                    azure_tenant_id_set=bool(tenant_id),
                    azure_client_id_set=bool(client_id),
                    azure_client_secret_set=bool(client_secret),
                    azure_subscription_id_set=bool(subscription_id),
                    operation="azure_startup_auth",
                    service="azure")

        if all([tenant_id, client_id, client_secret, subscription_id]):
            logger.debug("All Azure credentials found, proceeding with authentication",
                        operation="azure_startup_auth",
                        service="azure")

            # First, clear any corrupted Azure CLI cache files
            try:
                import pathlib
                azure_dir = pathlib.Path.home() / '.azure'
                msal_cache = azure_dir / 'msal_token_cache.json'
                azure_profile = azure_dir / 'azureProfile.json'

                # Remove corrupted cache files
                for cache_file in [msal_cache, azure_profile]:
                    if cache_file.exists():
                        cache_file.unlink()
                        logger.debug("Removed corrupted cache file at startup",
                                   cache_file=str(cache_file),
                                   operation="azure_startup_auth",
                                   service="azure")

                logger.debug("Azure CLI cache cleanup completed",
                           operation="azure_startup_auth",
                           service="azure")

            except Exception as e:
                logger.warning("Failed to clean Azure CLI cache at startup",
                             error=str(e),
                             operation="azure_startup_auth",
                             service="azure")

            # Use Azure CLI with service principal authentication
            login_cmd = [
                'az', 'login', '--service-principal',
                '-u', client_id,
                '-p', client_secret,
                '--tenant', tenant_id
            ]

            logger.debug("Running Azure CLI login command",
                        client_id=client_id,
                        tenant_id=tenant_id,
                        operation="azure_startup_auth",
                        service="azure")

            # Run the login command
            result = subprocess.run(
                login_cmd,
                capture_output=True,
                text=True,
                timeout=30
            )

            logger.debug("Azure CLI login command completed",
                        exit_code=result.returncode,
                        stdout_length=len(result.stdout) if result.stdout else 0,
                        stderr_length=len(result.stderr) if result.stderr else 0,
                        operation="azure_startup_auth",
                        service="azure")

            if result.returncode == 0:
                logger.debug("Azure CLI login successful, listing available subscriptions",
                           subscription_id=subscription_id,
                           operation="azure_startup_auth",
                           service="azure")

                # First, list available subscriptions to debug
                list_cmd = ['az', 'account', 'list', '--output', 'json']
                list_result = subprocess.run(
                    list_cmd,
                    capture_output=True,
                    text=True,
                    timeout=10
                )

                if list_result.returncode == 0:
                    import json
                    try:
                        subscriptions = json.loads(list_result.stdout)
                        available_subs = [sub.get('id', 'N/A') for sub in subscriptions]
                        logger.debug("Available subscriptions for service principal",
                                   available_subscriptions=available_subs,
                                   target_subscription=subscription_id,
                                   operation="azure_startup_auth",
                                   service="azure")
                    except json.JSONDecodeError as e:
                        logger.warning("Failed to parse subscription list",
                                     error=str(e),
                                     operation="azure_startup_auth",
                                     service="azure")
                else:
                    logger.warning("Failed to list available subscriptions",
                                 error=list_result.stderr,
                                 operation="azure_startup_auth",
                                 service="azure")

                # Set the subscription
                subscription_cmd = ['az', 'account', 'set', '-s', subscription_id]
                sub_result = subprocess.run(
                    subscription_cmd,
                    capture_output=True,
                    text=True,
                    timeout=10
                )

                logger.debug("Set subscription command completed",
                           exit_code=sub_result.returncode,
                           subscription_id=subscription_id,
                           stderr=sub_result.stderr if sub_result.stderr else None,
                           operation="azure_startup_auth",
                           service="azure")

                if sub_result.returncode == 0:
                    # Verify final status
                    verify_cmd = ['az', 'account', 'show']
                    verify_result = subprocess.run(verify_cmd, capture_output=True, text=True, timeout=10)

                    logger.debug("Azure CLI authenticated successfully at startup",
                               subscription_id=subscription_id,
                               operation="azure_startup_auth",
                               service="azure")
                else:
                    logger.error("Failed to set Azure subscription at startup",
                               subscription_id=subscription_id,
                               error=sub_result.stderr,
                               operation="azure_startup_auth",
                               service="azure")
            else:
                logger.error("Azure CLI login failed at startup",
                           error=result.stderr,
                           operation="azure_startup_auth",
                           service="azure")
        else:
            missing = []
            if not tenant_id: missing.append('AZURE_TENANT_ID')
            if not client_id: missing.append('AZURE_CLIENT_ID')
            if not client_secret: missing.append('AZURE_CLIENT_SECRET')
            if not subscription_id: missing.append('AZURE_SUBSCRIPTION_ID')

            logger.warning("Missing Azure credentials at startup - Azure will be disabled",
                         missing_credentials=missing,
                         operation="azure_startup_auth",
                         service="azure")

    except Exception as e:
        logger.error("Error during Azure authentication at startup",
                   error=str(e),
                   operation="azure_startup_auth",
                   service="azure")

    logger.debug("Azure authentication process complete",
                operation="azure_startup_auth",
                service="azure")