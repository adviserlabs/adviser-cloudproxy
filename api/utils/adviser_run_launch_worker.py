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
from private_skypilot.sky import Task, AWS, Azure, Resources, Storage, StorageMode, StoreType
from private_skypilot.sky.execution import launch
from private_skypilot.sky.core import tail_logs

# Import Django services after django.setup()
from api.services import job_service
from api.utils.logger import get_structured_logger
from api.utils.store_utils import add_store_with_retries, get_storage_mounts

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
    if len(sys.argv) != 14:
        logger.error("Invalid arguments provided", operation="argument_parsing", service="worker")
        print("Usage: python adviser_run_worker.py <run_command> <setup_command> <workdir> <cloud> <instance_type> <region> <cluster_name> <mount> <bucket_name> <clean> <job_id> <force_new_cluster> <stores>")
        sys.exit(1)

    run_command = sys.argv[1]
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

    return run_command, setup_command, workdir, cloud, instance_type, region, cluster_name, mount, bucket_name, clean, job_id, force_new_cluster, stores

run_command, setup_command, workdir, cloud, instance_type, region, cluster_name, mount, bucket_name, clean, job_id, force_new_cluster, stores = parse_arguments()

# Debug: Log Azure environment variables at startup (only in non-production)
if getattr(settings, 'ADVISER_ENV', 'dev') != 'prod':
    logger.debug("Worker starting", cloud=cloud, cluster_name=cluster_name, operation="worker_startup", service="worker")
    log_azure_env_vars()

cloud_provider = AWS() if cloud.lower() == "aws" else Azure()
storage_type = StoreType.S3 if cloud.lower() == "aws" else StoreType.AZURE
# Handle both force_new_cluster and existing cluster cases
if force_new_cluster:
    # New cluster: use separate setup and run commands
    final_setup = setup_command
    final_run = run_command
else:
    # Existing cluster: run_command contains combined command, no separate setup
    final_setup = ""
    final_run = run_command

# Add storage mount test to setup command if mount is configured
# Note: mount may be empty string but we still create storage if bucket_name is provided
if bucket_name != "":
    # Use "output" as default if mount is empty, consistent with the view logic
    actual_mount = mount if mount != "" else "output"
    storage_test_setup = f"""
# Create storage mount test file
mkdir -p ./{actual_mount}
echo "Storage mount test file created at $(date)" > ./{actual_mount}/Adviser_Output_Directory
"""
    # Combine with setup if we have one
    if final_setup:
        combined_setup = f"({final_setup}) && ({storage_test_setup})"
    else:
        combined_setup = storage_test_setup
else:
    combined_setup = final_setup

# Create environment variables dict for Azure credentials
task_envs: dict[str, str] = {}
for env in ['AZURE_SUBSCRIPTION_ID', 'AZURE_CLIENT_ID', 'AZURE_CLIENT_SECRET', 'AZURE_TENANT_ID']:
    val = os.environ.get(env)
    if val:
        task_envs[env] = val

task = Task(setup=combined_setup, run=final_run, workdir=workdir, envs=task_envs)

# Only set resources for new clusters, not existing ones
if force_new_cluster:
    _ = task.set_resources(Resources(cloud_provider, instance_type, region=region))

if stores:
    _ = task.update_storage_mounts(get_storage_mounts(stores))

if bucket_name != "":
    # Use "output" as default if mount is empty, consistent with the view logic
    actual_mount = mount if mount != "" else "output"

    if getattr(settings, 'ADVISER_ENV', 'dev') != 'prod':
        logger.debug("About to create storage", bucket_name=bucket_name, storage_type=str(storage_type), region=region, operation="storage_creation", service="worker")
        log_azure_env_vars()

    storage = Storage(name=bucket_name, persistent=False, mode=StorageMode.MOUNT)
    add_store_with_retries(storage, storage_type, region)
    if (cloud.lower() == "azure"):
            storage_account_name = storage.stores[StoreType.AZURE].storage_account_name
            resource_group_name = storage.stores[StoreType.AZURE].resource_group_name
            try:
                job_service.update_job_azure_storage(job_id, storage_account_name, resource_group_name)
            except Exception as e:
                logger.error("Failed to update job with Azure storage account", job_id=job_id, error=str(e), operation="storage_creation", service="worker")
                raise Exception("Failed to update job with Azure storage account")
    _ = task.update_storage_mounts({actual_mount: storage})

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
        actual_mount = mount if mount != "" else "output"
        logger.info("Job completed, allowing storage sync time", sync_wait_seconds=15, operation="storage_sync", service="worker")
        logger.info("Storage sync details", bucket_name=bucket_name, mount_path=actual_mount, operation="storage_sync", service="worker")

        import time
        time.sleep(15)
        logger.info("Storage sync wait period completed", operation="storage_sync", service="worker")

    # Use tail_logs exit code as primary indicator since SkyPilot messaging is inconsistent
    if tail_logs_exit_code == 0:
        os._exit(0)  # Success
    else:
        os._exit(1)  # Failure
