import sys
import os
import time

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
from private_skypilot.sky import Task, AWS, Azure, Resources, launch
from private_skypilot.sky.core import status
from api.utils.logger import get_structured_logger

# Initialize structured logger
logger = get_structured_logger()

# Check if DEBUG logging is enabled via Django settings
DEBUG_ENABLED = settings.DEBUG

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

def parse_arguments():
    if len(sys.argv) != 10:
        logger.error("Invalid arguments provided", operation="argument_parsing", service="cluster_worker")
        print("Usage: python cluster_create_worker.py <setup_command> <workdir> <cloud> <instance_type> <region> <cluster_name> <num_nodes> <storage_size> <nodeos_image_id>")
        sys.exit(1)

    setup_command = sys.argv[1]
    workdir = sys.argv[2]
    cloud = sys.argv[3]
    instance_type = sys.argv[4]
    region = sys.argv[5]
    cluster_name = sys.argv[6]
    num_nodes = int(sys.argv[7])
    storage_size_gib = int(sys.argv[8]) if sys.argv[8] != "" else None
    nodeos_image_id = sys.argv[9] if sys.argv[9] != "" else None

    return setup_command, workdir, cloud, instance_type, region, cluster_name, num_nodes, storage_size_gib, nodeos_image_id

def wait_for_cluster_up(cluster_name, timeout_minutes=60):
    """Wait for cluster to be UP, checking every 10 seconds"""
    logger.info("Waiting for cluster to be UP", cluster_name=cluster_name, operation="cluster_status_wait", service="cluster_worker")
    timeout_seconds = timeout_minutes * 60
    start_time = time.time()
    check_count = 0
    cluster_seen_before = False  # Track if we've seen the cluster in the list before

    while time.time() - start_time < timeout_seconds:
        try:
            check_count += 1
            elapsed_time = time.time() - start_time

            # Get cluster status
            cluster_statuses = status(cluster_names=[cluster_name])

            if DEBUG_ENABLED:
                logger.debug("Cluster status check performed",
                           cluster_name=cluster_name,
                           check_count=check_count,
                           elapsed_time=f"{elapsed_time:.1f}s",
                           timeout_seconds=f"{timeout_seconds}s",
                           operation="cluster_status_check")
                logger.debug("Raw cluster status response received",
                           cluster_name=cluster_name,
                           cluster_statuses=cluster_statuses,
                           operation="cluster_status_check")

            if cluster_statuses and len(cluster_statuses) > 0:
                cluster_seen_before = True  # Mark that we've seen the cluster
                cluster_info = cluster_statuses[0]
                cluster_status = cluster_info.get('status')

                # Use string value comparison as fallback due to enum identity issues
                status_value = cluster_status.value if hasattr(cluster_status, 'value') else str(cluster_status)

                if DEBUG_ENABLED:
                    logger.debug("Cluster detailed info retrieved",
                               cluster_name=cluster_name,
                               cluster_info=cluster_info,
                               operation="cluster_status_check")
                    logger.debug("Cluster status object parsed",
                               cluster_name=cluster_name,
                               status_type=type(cluster_status).__name__,
                               status_value=status_value,
                               operation="cluster_status_check")

                    # Log additional cluster details if available
                    if 'region' in cluster_info:
                        logger.debug("Cluster region info",
                                   cluster_name=cluster_name,
                                   region=cluster_info['region'],
                                   operation="cluster_status_check")
                    if 'handle' in cluster_info:
                        logger.debug("Cluster handle info",
                                   cluster_name=cluster_name,
                                   handle=cluster_info['handle'],
                                   operation="cluster_status_check")
                    if 'launched_at' in cluster_info:
                        logger.debug("Cluster launch time info",
                                   cluster_name=cluster_name,
                                   launched_at=cluster_info['launched_at'],
                                   operation="cluster_status_check")
                    if 'to_down' in cluster_info:
                        logger.debug("Cluster to_down info",
                                   cluster_name=cluster_name,
                                   to_down=cluster_info['to_down'],
                                   operation="cluster_status_check")

                if status_value == 'UP':
                    logger.info("Cluster status confirmed", cluster_name=cluster_name, status=status_value, operation="cluster_status_check", service="cluster_worker")
                    return True
                elif status_value == 'INIT':
                    logger.info("Cluster still initializing", cluster_name=cluster_name, status=cluster_status, operation="cluster_status_check", service="cluster_worker")
                    # Continue waiting - don't exit the function
                    pass
                elif status_value == 'STOPPED':
                    logger.error("Cluster creation failed - now STOPPED", cluster_name=cluster_name, status=status_value, reason="setup_failure_or_resource_allocation", operation="cluster_status_check", service="cluster_worker")
                    return False
                else:
                    logger.warning("Cluster has unexpected status", cluster_name=cluster_name, status=status_value, expected_statuses=["INIT", "UP", "STOPPED"], operation="cluster_status_check", service="cluster_worker")
                    return False
            else:
                # No cluster found in status - check if it disappeared after being seen
                if cluster_seen_before:
                    logger.error("Cluster disappeared from cluster list after initialization", cluster_name=cluster_name, troubleshooting="Check API server logs for ResourcesUnavailableError", operation="cluster_status_check", service="cluster_worker")
                    return False
                else:
                    logger.info("No status information available yet", cluster_name=cluster_name, operation="cluster_status_check", service="cluster_worker")

        except Exception as e:
            logger.error("Error checking cluster status (abnormal)", cluster_name=cluster_name, error=str(e), operation="cluster_status_check", service="cluster_worker")
            if DEBUG_ENABLED:
                logger.debug("Exception during cluster status check",
                           cluster_name=cluster_name,
                           exception_type=type(e).__name__,
                           exception_message=str(e),
                           operation="cluster_status_check")
                import traceback
                logger.debug("Full traceback for cluster status check exception",
                           cluster_name=cluster_name,
                           traceback=traceback.format_exc(),
                           operation="cluster_status_check")

        # Wait 15 seconds before checking again
        sleep_seconds = 15
        if DEBUG_ENABLED:
            next_check_count = check_count + 1
            logger.debug("Sleeping until next status check", cluster_name=cluster_name, check_number=next_check_count, sleep_seconds=sleep_seconds, operation="cluster_status_wait", service="cluster_worker")

        time.sleep(sleep_seconds)

    logger.error("Timeout waiting for cluster to be UP", cluster_name=cluster_name, timeout_minutes=timeout_minutes, operation="cluster_creation_timeout", service="cluster_worker")
    return False

setup_command, workdir, cloud, instance_type, region, cluster_name, num_nodes, storage_size_gib, nodeos_image_id = parse_arguments()

# Note: Removed debug logging to avoid interfering with subprocess stdout communication

logger.info("Cluster creation parameters", setup_command=setup_command, workdir=workdir, cloud=cloud, instance_type=instance_type, region=region, cluster_name=cluster_name, num_nodes=num_nodes, storage_size_gib=storage_size_gib, nodeos_image_id=nodeos_image_id, operation="cluster_creation_start", service="cluster_worker")
cloud = AWS() if cloud.lower() == "aws" else Azure()

# Create environment variables dict for Azure credentials
task_envs: dict[str, str] = {}
for env in ['AZURE_SUBSCRIPTION_ID', 'AZURE_CLIENT_ID', 'AZURE_CLIENT_SECRET', 'AZURE_TENANT_ID']:
    val = os.environ.get(env)
    if val:
        task_envs[env] = val

if getattr(settings, 'ADVISER_ENV', 'dev') != 'prod':
    log_azure_env_vars()

task = Task(setup=setup_command, workdir=workdir, num_nodes=num_nodes, envs=task_envs)

# Create resources with optional disk_size and image_id
resource_kwargs = {
    'cloud': cloud,
    'instance_type': instance_type,
    'region': region
}

if storage_size_gib is not None:
    resource_kwargs['disk_size'] = storage_size_gib

if nodeos_image_id is not None:
    resource_kwargs['image_id'] = nodeos_image_id
    logger.info("Using custom AMI for ARM64 instances", nodeos_image_id=nodeos_image_id, instance_type=instance_type, operation="resource_setup", service="cluster_worker")

task.set_resources(Resources(**resource_kwargs))

logger.info("Starting cluster creation", cluster_name=cluster_name, operation="cluster_creation_start", service="cluster_worker")

if DEBUG_ENABLED:
    logger.debug("Launching cluster with configuration",
               cluster_name=cluster_name,
               cloud=type(cloud).__name__,
               instance_type=instance_type,
               region=region,
               num_nodes=num_nodes,
               storage_size_gib=storage_size_gib,
               operation="cluster_launch")
    logger.debug("Starting Skypilot launch - this may take several minutes",
               cluster_name=cluster_name,
               operation="cluster_launch")

launch_start_time = time.time()
launch(task, cluster_name=cluster_name)
launch_end_time = time.time()

logger.info("Launch command completed, checking cluster status", cluster_name=cluster_name, operation="cluster_creation_launch_complete", service="cluster_worker")

if DEBUG_ENABLED:
    launch_duration = launch_end_time - launch_start_time
    logger.debug("Skypilot launch completed",
               cluster_name=cluster_name,
               launch_duration=f"{launch_duration:.1f}s",
               operation="cluster_launch")
    logger.debug("Beginning cluster status monitoring phase",
               cluster_name=cluster_name,
               operation="cluster_status_monitoring")

# Wait for cluster to be UP
if wait_for_cluster_up(cluster_name):
    logger.info("Cluster creation completed successfully", cluster_name=cluster_name, operation="cluster_creation_success", service="cluster_worker")
    sys.exit(0)
else:
    logger.error("Cluster creation failed or timed out", cluster_name=cluster_name, operation="cluster_creation_failure", service="cluster_worker")
    sys.exit(1)
