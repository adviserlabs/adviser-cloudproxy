import sys
import os
import logging

# Add the grandparent dir to sys.path
grandparent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.append(grandparent_dir)

from private_skypilot.sky import Task, Resources, AWS, Azure, Storage, StoreType, StorageMode
from private_skypilot.sky.execution import exec
from private_skypilot.sky.core import tail_logs
from api.utils.store_utils import add_store_with_retries
import requests
# Use absolute import instead of relative import
from api.services import job_service

# Use Django's logging configuration
import django
from django.conf import settings
django.setup()
logger = logging.getLogger(__name__)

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
Worker script that executes a command on an existing cloud cluster.

This script uses SkyPilot's exec function to run a command on an already provisioned 
cloud cluster. It streams the output back to the caller and can optionally 
terminate the cluster when the command completes.
"""

def parse_arguments():
    if len(sys.argv) != 11:
        print("Usage: python adviser_run_worker.py <run_command> <workdir> <cloud> <instance_type> <region> <cluster_name> <mount> <bucket_name> <clean> <job_id>")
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
    job_id = sys.argv[10]
    
    return run_command, workdir, cloud, instance_type, region, cluster_name, mount, bucket_name, clean, job_id

def main():
    run_command, workdir, cloud, instance_type, region, cluster_name, mount, bucket_name, clean, job_id = parse_arguments()
    clean = True if clean.lower() == "true" else False
    task = Task(run=run_command, workdir=workdir)
    if cloud.lower() == "aws":
        cloud_provider = AWS()
    elif cloud.lower() == "azure":
        cloud_provider = Azure()
    storage_type = StoreType.S3 if cloud.lower() == "aws" else StoreType.AZURE
    task.set_resources(Resources(cloud=cloud_provider, instance_type=instance_type, region=region))
    ACCESS_TOKEN = os.environ.get("ACCESS_TOKEN", "")
    if mount != "" and bucket_name != "":
        storage = Storage(name=bucket_name, mode=StorageMode.MOUNT)
        add_store_with_retries(storage, storage_type, region)
        if (cloud.lower() == "azure"):
                storage_account_name = storage.stores[StoreType.AZURE].storage_account_name
                resource_group_name = storage.stores[StoreType.AZURE].resource_group_name
                try:
                    job_service.update_job_azure_storage(job_id, storage_account_name, resource_group_name)
                except Exception as e:
                    print(f"Failed to update job with Azure storage account: {str(e)}")
                    raise Exception("Failed to update job with Azure storage account")
        task.set_storage_mounts({
                f'~/adviser_workdir/{mount}': storage
                })  
    # Execute the task without streaming, then tail logs with the job ID
    job_id, _ = exec(task, cluster_name=cluster_name, down=clean, stream_logs=False)
    # Stream the job logs to stdout using the job ID
    if job_id is not None:
        # Stream logs until job completes
        tail_logs_exit_code = tail_logs(cluster_name=cluster_name, job_id=job_id, follow=True)
        
        # Use tail_logs exit code as primary indicator since SkyPilot messaging is inconsistent
        if tail_logs_exit_code == 0:
            os._exit(0)  # Success
        else:
            os._exit(1)  # Failure
    else:
        logger.error("Error: Failed to get job ID from exec")
        os._exit(1)

if __name__ == "__main__":
    main()