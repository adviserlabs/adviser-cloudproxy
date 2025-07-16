import sys
import os
import time

# Add the grandparent dir to sys.path
grandparent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.append(grandparent_dir)

from private_skypilot.sky import Task, AWS, Azure, Resources, launch
from private_skypilot.sky.core import status
from private_skypilot.sky.utils.status_lib import ClusterStatus
from api.utils.logger import get_structured_logger

# Initialize structured logger
logger = get_structured_logger()

# Import Django settings to check DEBUG mode
import django
from django.conf import settings
if not settings.configured:
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'adviser_cloud_proxy.settings')
    django.setup()

# Check if DEBUG logging is enabled via Django settings
DEBUG_ENABLED = settings.DEBUG

def parse_arguments():
    if len(sys.argv) < 8 or len(sys.argv) > 10:
        print("Usage: python cluster_create_worker.py <setup_command> <workdir> <cloud> <instance_type> <region> <cluster_name> <instance_count> [storage_size] [image_id]")
        sys.exit(1)

    setup_command = sys.argv[1]
    workdir = sys.argv[2]
    cloud = sys.argv[3]
    instance_type = sys.argv[4]
    region = sys.argv[5]
    cluster_name = sys.argv[6]
    instance_count = int(sys.argv[7])

    # Optional storage_size_gib parameter
    storage_size_gib = None
    if len(sys.argv) >= 9 and sys.argv[8] != "":
        storage_size_gib = int(sys.argv[8])

    # Optional image_id parameter
    image_id = None
    if len(sys.argv) == 10 and sys.argv[9] != "":
        image_id = sys.argv[9]

    return setup_command, workdir, cloud, instance_type, region, cluster_name, instance_count, storage_size_gib, image_id

def wait_for_cluster_up(cluster_name, timeout_minutes=60):
    """Wait for cluster to be UP, checking every 10 seconds"""
    print(f"Waiting for cluster '{cluster_name}' to be UP...", flush=True)
    timeout_seconds = timeout_minutes * 60
    start_time = time.time()
    check_count = 0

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
                    print(f" - Cluster '{cluster_name}' is {status_value}!", flush=True)
                    if DEBUG_ENABLED:
                        logger.debug("Cluster successfully reached UP status",
                                   cluster_name=cluster_name,
                                   elapsed_time=f"{elapsed_time:.1f}s",
                                   check_count=check_count,
                                   operation="cluster_creation_success")
                    return True
                elif status_value == 'INIT':
                    print(f" - Cluster '{cluster_name}' is still initializing ({cluster_status})", flush=True)
                    if DEBUG_ENABLED:
                        logger.debug("Cluster still in INIT state, continuing to wait",
                                   cluster_name=cluster_name,
                                   status=status_value,
                                   operation="cluster_status_check")
                    # Continue waiting - don't exit the function
                    pass
                elif status_value == 'STOPPED':
                    print(f" - Cluster '{cluster_name}' failed during creation and is now STOPPED.", flush=True)
                    print(f" - This usually indicates a setup failure or resource allocation issue.", flush=True)
                    if DEBUG_ENABLED:
                        logger.debug("Cluster reached STOPPED state - creation failed",
                                   cluster_name=cluster_name,
                                   status=status_value,
                                   operation="cluster_creation_failure")
                    return False
                else:
                    print(f" - Cluster '{cluster_name}' has unexpected status: {status_value}", flush=True)
                    print(f" - This is unusual - cluster should be INIT, UP, or STOPPED during creation.", flush=True)
                    if DEBUG_ENABLED:
                        logger.debug("Cluster has unexpected status - this may indicate an issue",
                                   cluster_name=cluster_name,
                                   status=status_value,
                                   operation="cluster_status_check")
                    return False
            else:
                print(f" - No status information yet for cluster '{cluster_name}'", flush=True)
                if DEBUG_ENABLED:
                    logger.debug("No cluster status information returned - cluster may still be provisioning",
                               cluster_name=cluster_name,
                               operation="cluster_status_check")

        except Exception as e:
            print(f" - Error checking cluster status: {str(e)} (this is abnormal)", flush=True)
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

        # Wait 10 seconds before checking again
        if DEBUG_ENABLED:
            logger.debug("Sleeping before next status check",
                       cluster_name=cluster_name,
                       sleep_duration="10s",
                       next_check_count=check_count + 1,
                       operation="cluster_status_check")
        time.sleep(10)

    print(f"Timeout waiting for cluster '{cluster_name}' to be UP after {timeout_minutes} minutes (1 hour)", flush=True)
    if DEBUG_ENABLED:
        logger.debug("Cluster creation timed out",
                   cluster_name=cluster_name,
                   check_count=check_count,
                   timeout_minutes=timeout_minutes,
                   operation="cluster_creation_timeout")
    return False

setup_command, workdir, cloud, instance_type, region, cluster_name, instance_count, storage_size_gib, image_id = parse_arguments()
print(f"setup_command: {setup_command}", flush=True)
print(f"workdir: {workdir}", flush=True)
print(f"cloud: {cloud}", flush=True)
print(f"instance_type: {instance_type}", flush=True)
print(f"region: {region}", flush=True)
print(f"cluster_name: {cluster_name}", flush=True)
print(f"instance_count: {instance_count}", flush=True)
print(f"storage_size_gib: {storage_size_gib}", flush=True)
print(f"image_id: {image_id}", flush=True)
cloud = AWS() if cloud.lower() == "aws" else Azure()

# skypilot uses "num_nodes" for instance count
task = Task(setup=setup_command, workdir=workdir, num_nodes=instance_count)

# Create resources with optional disk_size and image_id
resource_kwargs = {
    'cloud': cloud,
    'instance_type': instance_type,
    'region': region
}

if storage_size_gib is not None:
    resource_kwargs['disk_size'] = storage_size_gib

if image_id is not None:
    resource_kwargs['image_id'] = image_id
    print(f"Using custom AMI: {image_id} (for ARM64 instances)", flush=True)

task.set_resources(Resources(**resource_kwargs))

print(f"Starting cluster creation for '{cluster_name}'...", flush=True)

if DEBUG_ENABLED:
    logger.debug("Launching cluster with configuration",
               cluster_name=cluster_name,
               cloud=type(cloud).__name__,
               instance_type=instance_type,
               region=region,
               instance_count=instance_count,
               storage_size_gib=storage_size_gib,
               operation="cluster_launch")
    logger.debug("Starting Skypilot launch - this may take several minutes",
               cluster_name=cluster_name,
               operation="cluster_launch")

launch_start_time = time.time()
launch(task, cluster_name=cluster_name)
launch_end_time = time.time()

print(f"Launch command completed. Checking cluster status...", flush=True)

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
    print(f"Cluster '{cluster_name}' creation completed successfully!", flush=True)
    sys.exit(0)
else:
    print(f"Cluster '{cluster_name}' creation failed or timed out.", flush=True)
    sys.exit(1)
