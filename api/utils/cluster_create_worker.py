import sys
import os

# Add the grandparent dir to sys.path
grandparent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.append(grandparent_dir)

from private_skypilot.sky import Task, AWS, Azure, Resources, launch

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

launch(task, cluster_name=cluster_name)
