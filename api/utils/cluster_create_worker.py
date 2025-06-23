import sys
import os
import time

# Add the grandparent dir to sys.path
grandparent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.append(grandparent_dir)

from private_skypilot.sky import Task, AWS, Azure, Resources, launch
from private_skypilot.sky.core import status
from private_skypilot.sky.utils.status_lib import ClusterStatus

def parse_arguments():
    if len(sys.argv) < 8 or len(sys.argv) > 9:
        print("Usage: python cluster_create_worker.py <setup_command> <workdir> <cloud> <instance_type> <region> <cluster_name> <instance_count> [storage_size]")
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
    if len(sys.argv) == 9:
        storage_size_gib = int(sys.argv[8])

    return setup_command, workdir, cloud, instance_type, region, cluster_name, instance_count, storage_size_gib

def wait_for_cluster_up(cluster_name, timeout_minutes=60):
    """Wait for cluster to be UP, checking every 10 seconds"""
    print(f"Waiting for cluster '{cluster_name}' to be UP...", flush=True)
    timeout_seconds = timeout_minutes * 60
    start_time = time.time()

    while time.time() - start_time < timeout_seconds:
        try:
            # Get cluster status
            cluster_statuses = status(cluster_names=[cluster_name])

            if cluster_statuses and len(cluster_statuses) > 0:
                cluster_info = cluster_statuses[0]
                cluster_status = cluster_info.get('status')

                # Use string value comparison as fallback due to enum identity issues
                status_value = cluster_status.value if hasattr(cluster_status, 'value') else str(cluster_status)

                if status_value == 'UP':
                    print(f" - Cluster '{cluster_name}' is {status_value}!", flush=True)
                    return True
                elif status_value == 'INIT':
                    print(f" - Cluster '{cluster_name}' is still initializing ({cluster_status})", flush=True)
                    # Continue waiting - don't exit the function
                    pass
                elif status_value == 'STOPPED':
                    print(f" - Cluster '{cluster_name}' failed during creation and is now STOPPED.", flush=True)
                    print(f" - This usually indicates a setup failure or resource allocation issue.", flush=True)
                    return False
                else:
                    print(f" - Cluster '{cluster_name}' has unexpected status: {status_value}", flush=True)
                    print(f" - This is unusual - cluster should be INIT, UP, or STOPPED during creation.", flush=True)
                    return False
            else:
                print(f" - No status information yet for cluster '{cluster_name}'", flush=True)

        except Exception as e:
            print(f" - Error checking cluster status: {str(e)} (this is abnormal)", flush=True)

        # Wait 10 seconds before checking again
        time.sleep(10)

    print(f"Timeout waiting for cluster '{cluster_name}' to be UP after {timeout_minutes} minutes (1 hour)", flush=True)
    return False

setup_command, workdir, cloud, instance_type, region, cluster_name, instance_count, storage_size_gib = parse_arguments()
print(f"setup_command: {setup_command}", flush=True)
print(f"workdir: {workdir}", flush=True)
print(f"cloud: {cloud}", flush=True)
print(f"instance_type: {instance_type}", flush=True)
print(f"region: {region}", flush=True)
print(f"cluster_name: {cluster_name}", flush=True)
print(f"instance_count: {instance_count}", flush=True)
print(f"storage_size_gib: {storage_size_gib}", flush=True)
cloud = AWS() if cloud.lower() == "aws" else Azure()

# skypilot uses "num_nodes" for instance count
task = Task(setup=setup_command, workdir=workdir, num_nodes=instance_count)

# Create resources with optional disk_size
resource_kwargs = {
    'cloud': cloud,
    'instance_type': instance_type,
    'region': region
}

if storage_size_gib is not None:
    resource_kwargs['disk_size'] = storage_size_gib

task.set_resources(Resources(**resource_kwargs))

print(f"Starting cluster creation for '{cluster_name}'...", flush=True)
launch(task, cluster_name=cluster_name)

print(f"Launch command completed. Checking cluster status...", flush=True)

# Wait for cluster to be UP
if wait_for_cluster_up(cluster_name):
    print(f"Cluster '{cluster_name}' creation completed successfully!", flush=True)
    sys.exit(0)
else:
    print(f"Cluster '{cluster_name}' creation failed or timed out.", flush=True)
    sys.exit(1)
