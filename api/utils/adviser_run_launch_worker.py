import sys
import os

# Add the grandparent dir to sys.path
grandparent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.append(grandparent_dir)

from private_skypilot.sky import Task, AWS, Azure, Resources, launch, Storage, StorageMode, StoreType
from api.utils.store_utils import add_store_with_retries
import requests

"""
Worker script that provisions a new cloud cluster and runs a command on it.

This script uses SkyPilot's launch function to create a new cloud cluster with the
specified resources, run a setup command followed by the main command, and optionally
terminate the cluster when the command completes. Output is streamed back to the caller.
"""

def parse_arguments():
    if len(sys.argv) != 12:
        print("Usage: python adviser_run_worker.py <run_command> <setup_command> <workdir> <cloud> <instance_type> <region> <cluster_name> <mount> <bucket_name> <clean> <job_id>")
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
    job_id = sys.argv[11]
    
    return run_command, setup_command, workdir, cloud, instance_type, region, cluster_name, mount, bucket_name, clean, job_id

run_command, setup_command, workdir, cloud, instance_type, region, cluster_name, mount, bucket_name, clean, job_id = parse_arguments()
clean = True if clean.lower() == "true" else False
cloud_provider = AWS() if cloud.lower() == "aws" else Azure()
storage_type = StoreType.S3 if cloud.lower() == "aws" else StoreType.AZURE
task = Task(setup=setup_command, run=run_command, workdir=workdir)
BACKEND_URL = os.environ.get("BACKEND_URL", "https://api.adviser.sh")
ACCESS_TOKEN = os.environ.get("ACCESS_TOKEN", "")
if mount != "" and bucket_name != "":
    storage = Storage(name=bucket_name, mode=StorageMode.MOUNT)
    add_store_with_retries(storage, storage_type)
    if (cloud.lower() == "azure"):
            storage_account_name = storage.stores[StoreType.AZURE].storage_account_name
            resource_group_name = storage.stores[StoreType.AZURE].resource_group_name
            response = requests.patch(f"{BACKEND_URL}/api/v1/jobs/{job_id}/azure-storage", json={
                "azureStorageAccount": storage_account_name,
                "azureStorageResourceGroup": resource_group_name
            }, headers={
                "Authorization": f"Bearer {ACCESS_TOKEN}"
            })
            if (response.status_code != 200):
                print(f"Failed to update job with Azure storage account: {response.status_code} - {response.text}")
                raise Exception("Failed to update job with Azure storage account")
    task.set_storage_mounts({
            f'~/adviser_workdir/{mount}': storage
            })  
task.set_resources(
    Resources(cloud=cloud_provider, instance_type=instance_type, region=region))
launch(task, cluster_name=cluster_name, down=clean)