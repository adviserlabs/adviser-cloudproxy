import sys
import os

# Add the grandparent dir to sys.path
grandparent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.append(grandparent_dir)

from private_skypilot.sky import Task, Resources, AWS, Azure, exec, Storage, StoreType, StorageMode

"""
Worker script that executes a command on an existing cloud cluster.

This script uses SkyPilot's exec function to run a command on an already provisioned 
cloud cluster. It streams the output back to the caller and can optionally 
terminate the cluster when the command completes.
"""

def parse_arguments():
    if len(sys.argv) != 10:
        print("Usage: python adviser_run_worker.py <run_command> <workdir> <cloud> <instance_type> <region> <cluster_name> <mount> <bucket_name> <clean>")
        sys.exit(1)
    run_command = sys.argv[1]
    workdir = sys.argv[2]
    cloud = sys.argv[3]
    instance_type = sys.argv[4]
    region = sys.argv[5]
    cluster_name = sys.argv[6]
    mount = sys.argv[7]
    bucket_name = sys.argv[8]
    clean = sys.argv[9]
    
    return run_command, workdir, cloud, instance_type, region, cluster_name, mount, bucket_name, clean

def main():
    run_command, workdir, cloud, instance_type, region, cluster_name, mount, bucket_name, clean = parse_arguments()
    clean = True if clean.lower() == "true" else False
    task = Task(run=run_command)
    if cloud.lower() == "aws":
        cloud = AWS()
    elif cloud.lower() == "azure":
        cloud = Azure()
    task.set_resources(Resources(cloud=cloud, instance_type=instance_type, region=region))
    # if mount != "" and bucket_name != "":
    #     storage = Storage(name=bucket_name, mode=StorageMode.MOUNT)
    #     storage.add_store(StorageType.S3)
    #     task.set_storage_mounts({
    #             f'~/adviser_workdir/{mount}': storage
    #             })  
    exec(task, cluster_name=cluster_name, down=clean)

if __name__ == "__main__":
    main()