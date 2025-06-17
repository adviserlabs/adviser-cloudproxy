import sys
import os
import logging

# Add the grandparent dir to sys.path
grandparent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.append(grandparent_dir)

from private_skypilot.sky import Task, AWS, Azure, Resources, Storage, StorageMode, StoreType
from private_skypilot.sky.execution import launch
from private_skypilot.sky.core import tail_logs
from api.utils.store_utils import add_store_with_retries
import requests

# Use Django's logging configuration
import django
from django.conf import settings
django.setup()

# Import Django services after django.setup()
from api.services import job_service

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
task.set_resources(
    Resources(cloud=cloud_provider, instance_type=instance_type, region=region))
# Launch the job with streaming enabled
job_id, handle = launch(task, cluster_name=cluster_name, down=clean, stream_logs=True, _quiet_optimizer=True)

# If job_id is None, it means only cluster creation happened (no job submitted)
# In this case, we should exit successfully since cluster creation completed
if job_id is None:
    logger.info("Cluster creation completed successfully")
    os._exit(0)  # Success - cluster created but no job to run
else:
    # Stream logs until job completes
    tail_logs_exit_code = tail_logs(cluster_name=cluster_name, job_id=job_id, follow=True)
    
    # Use tail_logs exit code as primary indicator since SkyPilot messaging is inconsistent
    if tail_logs_exit_code == 0:
        os._exit(0)  # Success
    else:
        os._exit(1)  # Failure