import sys
import os

# Add the grandparent dir to sys.path
grandparent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.append(grandparent_dir)

from private_skypilot.sky import Task, AWS, Azure, Resources, launch

"""
Worker script that provisions a new cloud cluster and runs a command on it.

This script uses SkyPilot's launch function to create a new cloud cluster with the
specified resources, run a setup command followed by the main command, and optionally
terminate the cluster when the command completes. Output is streamed back to the caller.
"""

def parse_arguments():
    if len(sys.argv) != 11:
        print("Usage: python adviser_run_worker.py <run_command> <setup_command> <workdir> <cloud> <instance_type> <region> <cluster_name> <mount> <bucket_name> <clean>")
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
    clean = sys.argv[10]
    
    return run_command, setup_command, workdir, cloud, instance_type, region, cluster_name, mount, bucket_name, clean

run_command, setup_command, workdir, cloud, instance_type, region, cluster_name, mount, bucket_name, clean = parse_arguments()
clean = True if clean.lower() == "true" else False
cloud = AWS() if cloud.lower() == "aws" else Azure()
task = Task(setup=setup_command, run=run_command, workdir=workdir)
# if mount != "" and bucket_name != "":
#     storage = Storage(name=bucket_name, mode=StorageMode.MOUNT)
#     storage.add_store(StorageType.S3)
#     task.set_storage_mounts({
#             f'~/adviser_workdir/{mount}': storage
#             })  
task.set_resources(
    Resources(cloud=cloud, instance_type=instance_type, region=region))
launch(task, cluster_name=cluster_name, down=clean)