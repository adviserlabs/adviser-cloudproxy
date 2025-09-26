import re
import sys
import os

# Add the grandparent dir to sys.path
grandparent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.append(grandparent_dir)

# Import Django settings to check DEBUG mode
import django
from django.conf import settings
if not settings.configured:
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'adviser_cloud_proxy.settings')
    django.setup()

# Now we can safely import Django-dependent modules
from private_skypilot.sky import Task, AWS, Azure, Resources, Storage, StoreType
from private_skypilot.sky.execution import launch
from private_skypilot.sky.core import tail_logs
from private_skypilot.sky.data.mounting_utils import get_az_mount_install_cmd, get_az_mount_cmd, get_mounting_command, get_s3_mount_cmd, get_s3_mount_install_cmd

# Import Django services after django.setup()
from api.services import job_service
from api.utils.logger import get_structured_logger
from api.utils.store_utils import add_store_with_retries

# Use structured logger instead of standard logging
logger = get_structured_logger()

def log_azure_env_vars():
    """Log all Azure environment variables for debugging"""
    azure_env_vars: dict[str, str] = {}
    for key, value in os.environ.items():
        if key.startswith('AZURE_'):
            # Mask sensitive values
            if any(sensitive in key.lower() for sensitive in ['secret', 'password', 'key', 'token']):
                azure_env_vars[key] = '***MASKED***'
            else:
                azure_env_vars[key] = value

    if getattr(settings, 'ADVISER_ENV', 'dev') != 'prod':
        logger.debug("Azure environment variables", azure_env_vars=azure_env_vars, operation="environment_setup", service="worker")

# Force all SkyPilot output to go to stdout
class StdoutWrapper:
    def write(self, text):
        sys.stdout.write(text)
        sys.stdout.flush()

    def flush(self):
        sys.stdout.flush()

# Replace stderr with stdout wrapper to capture all output
sys.stderr = StdoutWrapper()

"""
Worker script that provisions a new cloud cluster and runs a command on it.

This script uses SkyPilot's launch function to create a new cloud cluster with the
specified resources, run a setup command followed by the main command, and optionally
terminate the cluster when the command completes. Output is streamed back to the caller.
"""

def parse_arguments():
    if len(sys.argv) != 15:
        logger.error("Invalid arguments provided", operation="argument_parsing", service="worker")
        print("Usage: python adviser_run_launch_worker.py <run_command> <setup_command> <workdir> <cloud> <instance_type> <region> <cluster_name> <mount> <bucket_name> <clean> <job_id> <force_new_cluster> <stores> <num_nodes>")
        sys.exit(1)

    run = sys.argv[1]
    setup_command = sys.argv[2]
    workdir = sys.argv[3]
    cloud = sys.argv[4]
    instance_type = sys.argv[5]
    region = sys.argv[6]
    cluster_name = sys.argv[7]
    mount = sys.argv[8]
    bucket_name = sys.argv[9]
    clean = sys.argv[10].lower() == "true"
    job_id = sys.argv[11]
    force_new_cluster = sys.argv[12].lower() == "true"
    stores = sys.argv[13].split(",") if sys.argv[13] != "" else None
    num_nodes = int(sys.argv[14])

    return run, setup_command, workdir, cloud, instance_type, region, cluster_name, mount, bucket_name, clean, job_id, force_new_cluster, stores, num_nodes

run, setup_command, workdir, cloud, instance_type, region, cluster_name, mount, bucket_name, clean, job_id, force_new_cluster, stores, num_nodes = parse_arguments()

# Debug: Log Azure environment variables at startup (only in non-production)
if getattr(settings, 'ADVISER_ENV', 'dev') != 'prod':
    logger.debug("Worker starting", cloud=cloud, cluster_name=cluster_name, operation="worker_startup", service="worker")
    log_azure_env_vars()

cloud_provider = AWS() if cloud.lower() == "aws" else Azure()
storage_type = StoreType.S3 if cloud.lower() == "aws" else StoreType.AZURE

setup = ""

# New cluster: use separate setup command
if force_new_cluster:
    setup = setup_command

# Add storage mount test to setup command if mount is configured
# Note: mount may be empty string but we still create storage if bucket_name is provided
if bucket_name != "":
    storage_test_setup = f'mkdir -p ./{mount} && echo "Storage mount test file created at $(date)" > ./{mount}/Adviser_Output_Directory'

    # Combine with setup if we have one
    if setup:
        setup = f"({setup}) && ({storage_test_setup})"
    else:
        setup = storage_test_setup

if stores:
    for store in stores:
        x = store.split(' ')
        envs, url = x[:-1], x[-1]

        stores_setup = ""

        azure_match = re.match(r"https://(.+)\.blob\.core\.windows\.net/(.+)", url)
        if azure_match:
            storage_account_name = azure_match.group(1)
            container_name = azure_match.group(2)

            mount_path = container_name
            azure_client_id = None
            azure_client_secret = None
            azure_tenant_id = None

            for env in envs:
                if env.startswith("PWD="):
                    mount_path = env.split("=")[1]
                if env.startswith("AZURE_CLIENT_ID="):
                    azure_client_id = env.split("=")[1]
                if env.startswith("AZURE_CLIENT_SECRET="):
                    azure_client_secret = env.split("=")[1]
                if env.startswith("AZURE_TENANT_ID="):
                    azure_tenant_id = env.split("=")[1]

            if azure_client_id and azure_client_secret and azure_tenant_id:
                mount_cmd = get_az_mount_cmd(container_name, storage_account_name, mount_path, azure_client_id=azure_client_id, azure_client_secret=azure_client_secret, azure_tenant_id=azure_tenant_id)
            else:
                mount_cmd = get_az_mount_cmd(container_name, storage_account_name, mount_path)

            stores_setup = get_mounting_command(mount_path, get_az_mount_install_cmd(), mount_cmd)

        s3_match = re.match(r"s3://(.+)", url)
        if s3_match:
            bn = s3_match.group(1)

            mount_path = bn
            aws_access_key_id = None
            aws_secret_access_key = None

            for env in envs:
                if env.startswith("PWD="):
                    mount_path = env.split("=")[1]
                if env.startswith("AWS_ACCESS_KEY_ID="):
                    aws_access_key_id = env.split("=")[1]
                if env.startswith("AWS_SECRET_ACCESS_KEY="):
                    aws_secret_access_key = env.split("=")[1]

            mount_cmd = get_s3_mount_cmd(bn, mount_path)

            if aws_access_key_id and aws_secret_access_key:
                mount_cmd = f"export AWS_ACCESS_KEY_ID={aws_access_key_id}; export AWS_SECRET_ACCESS_KEY={aws_secret_access_key}; {mount_cmd}"

            # Mitigate bug where mount is not populated when accessed immediately
            mount_cmd += " && sleep 1"

            stores_setup = get_mounting_command(mount_path, get_s3_mount_install_cmd(), mount_cmd)

        if not azure_match and not s3_match:
            raise Exception(f"Unsupported store URL: {url}")

        if setup:
            setup = f"({setup}) && ({stores_setup})"
        else:
            setup = stores_setup

# Environment variables for creating an Azure cluster
envs: dict[str, str] = {}
if cloud.lower() == "azure":
    for env in ['AZURE_SUBSCRIPTION_ID', 'AZURE_CLIENT_ID', 'AZURE_CLIENT_SECRET', 'AZURE_TENANT_ID']:
        val = os.environ.get(env)
        if val:
            envs[env] = val

task = Task(setup=setup, run=run, envs=envs, workdir=workdir, num_nodes=num_nodes)

# Only set resources for new clusters, not existing ones
if force_new_cluster:
    _ = task.set_resources(Resources(cloud_provider, instance_type, region=region))

if bucket_name:
    if getattr(settings, 'ADVISER_ENV', 'dev') != 'prod':
        logger.debug("About to create storage", bucket_name=bucket_name, storage_type=str(storage_type), region=region, operation="storage_creation", service="worker")
        log_azure_env_vars()

    storage = Storage(name=bucket_name, persistent=False)
    add_store_with_retries(storage, storage_type, region)
    if cloud.lower() == "azure":
            storage_account_name = storage.stores[StoreType.AZURE].storage_account_name
            resource_group_name = storage.stores[StoreType.AZURE].resource_group_name
            try:
                job_service.update_job_azure_storage(job_id, storage_account_name, resource_group_name)
            except Exception as e:
                logger.error("Failed to update job with Azure storage account", job_id=job_id, error=str(e), operation="storage_creation", service="worker")
                raise Exception("Failed to update job with Azure storage account")
    _ = task.update_storage_mounts({mount: storage})

# Launch the job with SkyPilot's built-in cleanup behavior
job_id, handle = launch(task, cluster_name=cluster_name, down=clean, stream_logs=True, _quiet_optimizer=True)

# If job_id is None, it means only cluster creation happened (no job submitted)
# In this case, we should exit successfully since cluster creation completed
if job_id is None:
    logger.info("Cluster creation completed successfully", operation="cluster_creation", service="cluster")
    os._exit(0)  # Success - cluster created but no job to run
else:
    # Stream logs until job completes
    tail_logs_exit_code = tail_logs(cluster_name=cluster_name, job_id=job_id, follow=True)

    # Allow time for storage sync - files may take 10-15 seconds to appear in cloud buckets
    # due to SkyPilot's write-back delays (1s) and cache polling intervals (10s)
    if bucket_name != "":
        logger.info("Job completed, allowing storage sync time", sync_wait_seconds=15, operation="storage_sync", service="worker")
        logger.info("Storage sync details", bucket_name=bucket_name, mount_path=mount, operation="storage_sync", service="worker")

        import time
        time.sleep(15)
        logger.info("Storage sync wait period completed", operation="storage_sync", service="worker")

    # Use tail_logs exit code as primary indicator since SkyPilot messaging is inconsistent
    if tail_logs_exit_code == 0:
        os._exit(0)  # Success
    else:
        os._exit(1)  # Failure
