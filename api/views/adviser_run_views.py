from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from api.serializers import AdviserRunSerializer
from api.utils.logger import get_structured_logger, filter_subprocess_output_regex
from rest_framework import status
from django.http import StreamingHttpResponse
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiExample
from drf_spectacular.types import OpenApiTypes
from threading import Thread
import os
import requests
import subprocess
from ..utils.constants import WORK_DIR_UPLOADS_DIR
from ..utils.file_utils import unzip_and_rename
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from private_skypilot.sky import Storage, StoreType, StorageMode
import hashlib
import base64
from ..services import aws_service, azure_service, cluster_service, job_service
from ..utils import get_user_id_from_request
from django.conf import settings


class AdviserRunView(APIView):
    """
    Run a job on an existing cloud cluster.

    This endpoint executes a command on the specified cluster and streams the output back.
    """
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=AdviserRunSerializer,
        responses={200: OpenApiTypes.STR},
        description="Run a command on an existing cloud cluster",
        examples=[
            OpenApiExample(
                "Run Adviser Job",
                value={
                    "cluster_id": "239",
                    "cloud": "aws",
                    "region": "us-west-2",
                    "instance_type": "p3.2xlarge",
                    "setup": "pip check",
                    "run": "python train.py",
                    "zip_file": "binary file content",
                    "work_dir": "/workdir",
                    "mount": "/data",
                    "image_id": "ami-0abcdef1234567890"
                }
            )
        ]
    )
    def post(self, request):
        serializer = AdviserRunSerializer(data=request.data)
        if serializer.is_valid():
            logger = get_structured_logger()
            job_run_info = serializer.validated_data
            user_id = get_user_id_from_request(request)
            logger.info("Job run info received", job_run_info=job_run_info, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
            logger.info("Raw request data", request_data=request.data, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")  # Debug what client is sending

            # Determine cloud provider early to fetch appropriate credentials
            cloud_provider = None
            cluster_info = None
            if "cluster_id" in job_run_info and job_run_info["cluster_id"]:
                # Get cloud provider from existing cluster
                try:
                    cluster_info = cluster_service.get_cluster_by_id(job_run_info['cluster_id'])
                    cloud_provider = cluster_info['cloud']
                    logger.info("Using existing cluster with cloud provider", cluster_id=job_run_info['cluster_id'], cloud_provider=cloud_provider, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")

                    # Override any client-provided cluster configuration when using existing cluster
                    overridden_fields = []
                    if 'cloud' in job_run_info and job_run_info['cloud'] != cloud_provider:
                        overridden_fields.append(f"cloud: '{job_run_info['cloud']}' → '{cloud_provider}'")
                        job_run_info['cloud'] = cloud_provider
                    if 'region' in job_run_info and job_run_info['region'] != cluster_info['region']:
                        overridden_fields.append(f"region: '{job_run_info['region']}' → '{cluster_info['region']}'")
                        job_run_info['region'] = cluster_info['region']
                    if 'instance_type' in job_run_info and job_run_info['instance_type'] != cluster_info['instance_type']:
                        overridden_fields.append(f"instance_type: '{job_run_info['instance_type']}' → '{cluster_info['instance_type']}'")
                        job_run_info['instance_type'] = cluster_info['instance_type']
                    # Note: instance_count is not stored in cluster table, so we'll ignore any client-provided value
                    if 'instance_count' in job_run_info:
                        overridden_fields.append(f"instance_count: ignoring client value '{job_run_info['instance_count']}'")
                        del job_run_info['instance_count']  # Remove it entirely

                    if overridden_fields:
                        logger.warning("Using existing cluster - ignoring client-provided values", cluster_id=job_run_info['cluster_id'], overridden_fields=overridden_fields, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")

                except Exception as e:
                    logger.error("Failed to get cluster info for existing cluster", cluster_id=job_run_info['cluster_id'], error=str(e), user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                    return Response({"message": "Failed to get cluster info", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)
            else:
                # Use cloud provider from request for new cluster
                cloud_provider = job_run_info.get('cloud')
                logger.info("Creating new cluster with cloud provider", cloud_provider=cloud_provider, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")

            # Get credentials based on cloud provider
            aws_credentials = None
            azure_credentials = None

            if cloud_provider == 'aws':
                try:
                    aws_credentials = aws_service.get_aws_credentials(user_id)
                    logger.info("AWS credentials retrieved", cloud_provider=cloud_provider, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                except Exception as e:
                    logger.error("Failed to get AWS credentials", error=str(e), user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                    return Response({"error": "Failed to get AWS credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            elif cloud_provider == 'azure':
                try:
                    azure_credentials = azure_service.get_azure_credentials(user_id)
                    logger.info("Azure credentials retrieved", cloud_provider=cloud_provider, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                except Exception as e:
                    logger.error("Failed to get Azure credentials", error=str(e), user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                    return Response({"error": "Failed to get Azure credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            else:
                logger.error("Unsupported cloud provider", cloud_provider=cloud_provider, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                return Response({"error": "Unsupported cloud provider", "cloud_provider": cloud_provider}, status=status.HTTP_400_BAD_REQUEST)

            # Set environment variables based on cloud provider
            env_vars = {
                "ACCESS_TOKEN": str(request.auth),
                "SKYPILOT_MINIMIZE_LOGGING": settings.SKYPILOT_MINIMIZE_LOGGING,
                "SKYPILOT_DEBUG": settings.SKYPILOT_DEBUG,
                "PYTHONUNBUFFERED": "1",
            }

            if cloud_provider == 'aws' and aws_credentials:
                env_vars.update({
                    "AWS_ACCESS_KEY_ID": aws_credentials['accessKeyId'],
                    "AWS_SECRET_ACCESS_KEY": aws_credentials['secretAccessKey'],
                    "AWS_SESSION_TOKEN": aws_credentials['sessionToken'],
                })
            elif cloud_provider == 'azure' and azure_credentials:
                env_vars.update({
                    "AZURE_TENANT_ID": azure_credentials['azureTenantId'],
                    "AZURE_CLIENT_ID": azure_credentials['azureClientId'],
                    "AZURE_CLIENT_SECRET": azure_credentials['azureClientSecret'],
                    "AZURE_SUBSCRIPTION_ID": azure_credentials['azureSubscriptionId'],
                    "AZURE_AUTH_METHOD": "service_principal",  # Force service principal auth
                    "AZURE_STORAGE_ACCOUNT": azure_credentials.get('storageAccount', ''),
                    "ARM_TENANT_ID": azure_credentials['azureTenantId'],  # Alternative env var names
                    "ARM_CLIENT_ID": azure_credentials['azureClientId'],
                    "ARM_CLIENT_SECRET": azure_credentials['azureClientSecret'],
                    "ARM_SUBSCRIPTION_ID": azure_credentials['azureSubscriptionId'],
                })
            def create_worker_stream(worker_cmd, job_id, cluster_id, is_new_cluster=False):
                """Create a streaming response for worker execution with retry logic and status tracking"""
                import time
                import re

                def worker_stream():
                    max_retries = 10
                    retry_count = 0

                    while retry_count <= max_retries:
                        try:
                            logger.info("Starting worker process", attempt=retry_count + 1, max_attempts=max_retries + 1, job_id=job_id, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")

                            process = subprocess.Popen(
                                worker_cmd,
                                env={**os.environ, **env_vars},
                                stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT,
                                universal_newlines=True,
                                bufsize=1
                            )

                            # Update job status to RUNNING once worker process starts successfully
                            if retry_count == 0:  # Only update status on first attempt
                                try:
                                    job_service.update_job_status(job_id, "RUNNING")
                                    logger.info("Job status updated to RUNNING", job_id=job_id, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                                except Exception as e:
                                    logger.error("Failed to update job status to RUNNING", job_id=job_id, error=str(e), user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")

                            # Track output to detect if stream ended prematurely
                            output_lines = []
                            process_completed = False
                            definitive_messages = [
                                "Launch command completed",
                                "Job submitted, ID:",
                                "Storage sync wait period completed",
                                "Cluster creation completed successfully",
                                "Task submitted, Job ID:",
                                "Job completed with exit code"
                            ]

                            # Start a thread to monitor process completion
                            def monitor_process():
                                nonlocal process_completed
                                exit_code = process.wait()
                                process_completed = True
                                logger.info("Job completed", job_id=job_id, exit_code=exit_code, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")

                                # Update job status based on exit code
                                if exit_code != 0:
                                    job_status = "FAIL"
                                    logger.info("Job failed", job_id=job_id, exit_code=exit_code, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                                else:
                                    job_status = "SUCCESS"
                                    logger.info("Job succeeded", job_id=job_id, exit_code=exit_code, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")

                                logger.info("Attempting to update job status", job_id=job_id, job_status=job_status, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                                try:
                                    result = job_service.update_job_status(job_id, job_status)
                                    logger.info("Job status update result", job_id=job_id, result=result, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                                    logger.info("Job status successfully updated", job_id=job_id, job_status=job_status, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")

                                    # Double-check by reading the job back
                                    time.sleep(0.5)  # Brief delay to ensure persistence
                                    try:
                                        from ..utils import get_user_id_from_request
                                        # We don't have user_id here, so let's get job without user validation
                                        from ..models import Job
                                        try:
                                            job = Job.objects.get(id=job_id)
                                            actual_status = job.status
                                        except Job.DoesNotExist:
                                            actual_status = "NOT_FOUND"
                                        logger.info("VERIFICATION: Job actual status in DB", job_id=job_id, actual_status=actual_status, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                                    except Exception as verify_error:
                                        logger.error("Failed to verify job status", job_id=job_id, error=str(verify_error), user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")

                                except Exception as e:
                                    logger.error("Failed to update job status", job_id=job_id, job_status=job_status, error=str(e), user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                                    logger.error("Exception details", job_id=job_id, exception_class=e.__class__.__name__, error=str(e), user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                                    import traceback
                                    logger.error("Traceback", job_id=job_id, traceback=traceback.format_exc(), user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")

                                # Set cluster status based on whether it's new or existing
                                if is_new_cluster:
                                    # New clusters get cleaned up by SkyPilot (down=clean)
                                    cluster_status = "DELETED"
                                    logger.info("Marking new cluster as DELETED (SkyPilot will handle cleanup)", cluster_id=cluster_id, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                                else:
                                    # Existing clusters should be returned to READY status for reuse
                                    cluster_status = "READY"
                                    logger.info("Returning existing cluster to READY status for reuse", cluster_id=cluster_id, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")

                                try:
                                    cluster_service.update_cluster_status(cluster_id, cluster_status)
                                    logger.info("Cluster status updated", cluster_id=cluster_id, cluster_status=cluster_status, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                                except Exception as e:
                                    logger.error("Failed to update cluster status", cluster_id=cluster_id, cluster_status=cluster_status, error=str(e), user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")

                            Thread(target=monitor_process, daemon=True).start()

                            # Stream output and collect for analysis
                            for line in process.stdout:
                                filtered_line = filter_subprocess_output_regex(line)
                                if filtered_line.strip():
                                    output_lines.append(filtered_line)

                                    # Replace SkyPilot job ID with Adviser job ID format
                                    job_id_pattern = r"Job submitted, ID: (\d+)"
                                    match = re.search(job_id_pattern, filtered_line)
                                    if match:
                                        skypilot_job_id = match.group(1)
                                        filtered_line = re.sub(job_id_pattern, f"Job submitted, ID: Adviser-{job_id}", filtered_line)
                                        logger.info("Replaced SkyPilot job ID", skypilot_job_id=skypilot_job_id, adviser_job_id=job_id, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")

                                    yield f"{filtered_line.strip()}\n"

                            # Check if we got a definitive completion message
                            output_text = " ".join(output_lines)
                            has_definitive_message = any(msg in output_text for msg in definitive_messages)

                            # Wait a bit for process to complete
                            time.sleep(2.0)

                            if process_completed or has_definitive_message:
                                logger.info("Worker process completed successfully", process_completed=process_completed, has_definitive_message=has_definitive_message, job_id=job_id, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                                return  # Success - exit retry loop
                            else:
                                logger.warning("Stream ended without definitive completion message", output_lines_count=len(output_lines), job_id=job_id, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                                logger.warning("Last few output lines", last_lines=output_lines[-5:] if len(output_lines) >= 5 else output_lines, job_id=job_id, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")

                                # Check if this was just cluster creation ending early but successfully
                                if any("Waiting for cluster" in line and "to be UP" in line for line in output_lines):
                                    logger.info("Detected cluster creation in progress - this might be a premature stream termination")

                                # Terminate the process if still running
                                if process.poll() is None:
                                    logger.info("Terminating incomplete process")
                                    process.terminate()
                                    time.sleep(1.0)
                                    if process.poll() is None:
                                        process.kill()

                                # Don't retry if we're at max attempts
                                if retry_count >= max_retries:
                                    logger.error("Max retries reached, giving up", max_retries=max_retries, job_id=job_id, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                                    yield f"ERROR: Stream terminated without completion after {max_retries + 1} attempts\n"
                                    return

                                # Calculate exponential backoff delay
                                delay = 0.5 * (2 ** retry_count)  # 0.5s, 1s, 2s, 4s, 8s, etc.
                                logger.info("Retrying job run", delay_seconds=delay, attempt=retry_count + 1, max_attempts=max_retries + 1, job_id=job_id, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                                yield f"INFO: Stream ended prematurely, retrying in {delay} seconds...\n"
                                time.sleep(delay)
                                retry_count += 1

                        except Exception as e:
                            logger.error("Worker process failed with exception", error=str(e), job_id=job_id, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                            if retry_count >= max_retries:
                                logger.error("Max retries reached after exception, giving up", max_retries=max_retries, error=str(e), job_id=job_id, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                                yield f"ERROR: Worker process failed after {max_retries + 1} attempts: {str(e)}\n"
                                return

                            # Calculate exponential backoff delay
                            delay = 0.5 * (2 ** retry_count)
                            logger.info("Retrying after exception", delay_seconds=delay, attempt=retry_count + 1, max_attempts=max_retries + 1, error=str(e), job_id=job_id, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                            yield f"INFO: Process failed with exception, retrying in {delay} seconds...\n"
                            time.sleep(delay)
                            retry_count += 1

                return worker_stream()

            # Determine cluster strategy: specific cluster ID, find available, or create new
            create_new_cluster = False

            if "cluster_id" in job_run_info and job_run_info["cluster_id"]:
                # Case 1: Specific cluster ID provided - use that cluster (already retrieved above)
                logger.info("Using specified cluster ID", cluster_id=job_run_info['cluster_id'], user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                if cluster_info['status'] != "READY":
                    logger.error("Cluster is not ready", cluster_id=job_run_info['cluster_id'], cluster_status=cluster_info['status'], user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                    return Response({"message": "Cluster is not ready", "cluster_id": job_run_info['cluster_id'], "status": "error"}, status=status.HTTP_400_BAD_REQUEST)
                logger.info("Using existing cluster", cluster_info=cluster_info, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
            else:
                # Case 2: No cluster ID - try to find available cluster
                logger.info("No cluster ID provided, looking for available cluster")
                try:
                    # Look for READY clusters for this user with matching specs
                    available_clusters = cluster_service.get_clusters_for_user(user_id)
                    suitable_cluster = None
                    for cluster in available_clusters:
                        if (cluster['status'] == 'READY' and
                            cluster['cloud'] == job_run_info['cloud'] and
                            cluster['region'] == job_run_info['region'] and
                            cluster['instance_type'] == job_run_info['instance_type']):
                            suitable_cluster = cluster
                            break

                    if suitable_cluster:
                        logger.info("Found suitable existing cluster", cluster_id=suitable_cluster['id'], user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                        cluster_info = suitable_cluster
                    else:
                        # Case 3: No suitable cluster found - create new one
                        logger.info("No suitable cluster found, creating new cluster")
                        create_new_cluster = True
                except Exception as e:
                    logger.error("Error looking for available clusters", error=str(e), user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                    # Fall back to creating new cluster
                    create_new_cluster = True

            if create_new_cluster:
                # Validate that zip_file is provided for new cluster creation
                if 'zip_file' not in request.FILES:
                    return Response({"message": "zip_file is required when creating a new cluster", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)

                logger.info("Creating new cluster")
                # Create a cluster in local database with INUSE status
                try:
                    cluster_info = cluster_service.create_cluster(
                        user_id=user_id,
                        cloud=job_run_info['cloud'],
                        instance_type=job_run_info['instance_type'],
                        region=job_run_info['region'],
                        setup=job_run_info['setup'],
                        work_dir=job_run_info['work_dir'],
                        status="INUSE"  # Set status to INUSE
                    )
                    logger.info("Cluster to be created", cluster_info=cluster_info, user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                    cluster_name = cluster_info['name']
                    cluster_id = cluster_info['id']
                except Exception as e:
                    logger.error("Failed to create cluster", error=str(e), user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                    return Response({"message": "Failed to create cluster", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)

                # Create a job record in the local database first to get job_id
                try:
                    job = job_service.create_job(
                        user_id=user_id,
                        run=job_run_info["run"],
                        work_dir="",  # Will update after zip processing
                        setup=cluster_info["setup"],
                        mount=job_run_info["mount"],
                        cloud=cluster_info["cloud"],
                        cluster_id=cluster_id
                    )
                    job_id = job["id"]
                except Exception as e:
                    logger.error("Failed to create job", cluster_id=cluster_id, error=str(e))
                    # Mark cluster as DELETED
                    try:
                        cluster_service.update_cluster_status(cluster_id, "DELETED")
                    except Exception as delete_error:
                        logger.error("Failed to update cluster status to DELETED", cluster_id=cluster_id, error=str(delete_error))
                    return Response({"message": "Failed to create job", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)

                # Save the uploaded zip file
                zip_file = request.FILES['zip_file']
                zip_file_path = f"{WORK_DIR_UPLOADS_DIR}/{cluster_name}_job_{job_id}_workdir_{zip_file.name}"
                default_storage.save(zip_file_path, ContentFile(zip_file.read()))

                # Unzip the file and rename the unzipped folder to {cluster_name}_job_{job_id}_workdir
                folder_name = f"{cluster_name}_job_{job_id}"
                unzip_and_rename(zip_file_path, folder_name)

                # Get the path to the unzipped folder
                unzipped_folder_path = f"{WORK_DIR_UPLOADS_DIR}/{folder_name}_workdir"
                job_run_info['work_dir'] = unzipped_folder_path

                logger.info("WARNING: adviser_run_views code path reached that does not inject secrets.  If your job expects secrets to be injected, that may not happen.  This code path should not be reached.")

                # Always create a bucket for job output - default to "output" if no mount specified
                mount_dir = job_run_info["mount"] if job_run_info["mount"] != "" else "output"

                # Clean mount directory from workdir to prevent mount conflicts
                mount_path_in_workdir = f"{unzipped_folder_path}/{mount_dir}"
                if os.path.exists(mount_path_in_workdir):
                    import shutil
                    shutil.rmtree(mount_path_in_workdir)
                    logger.info("Cleaned mount directory to prevent mount conflicts", mount_path=mount_path_in_workdir)

                # Update job record with the correct work_dir path
                try:
                    job_service.update_job_work_dir(job_id, job_run_info["work_dir"])
                except Exception as e:
                    logger.error("Failed to update job work_dir", job_id=job_id, error=str(e))

                logger.info("DEBUG: Mount configuration", job_run_info_mount=job_run_info['mount'], mount_dir=mount_dir)

                # Implement output directory algorithm: use output_dir-{jobid} pattern
                user_provided_output_dir_symlinked_to_real = mount_dir if mount_dir else "output"

                # Keep original bucket naming - only change the mount directory
                if cluster_info["cloud"] == "aws":
                    bucket_name = f"adviser-{aws_credentials['accessKeyId']}-c{cluster_id}-j{job_id}".lower()
                elif cluster_info["cloud"] == "azure":
                    client_hash = hashlib.sha256(azure_credentials['azureClientId'].encode()).hexdigest()[:10]  # 10 hex chars
                    bucket_name = f"adv{client_hash}c{cluster_id}j{job_id}"[:24].lower()
                # Update bucket name in local database
                try:
                    job_service.update_job_bucket_name(job_id, bucket_name)
                    logger.info("Bucket name updated in local database")
                except Exception as e:
                    logger.error("Failed to update bucket name", job_id=job_id, error=str(e))

                # Implement output directory algorithm: modify setup and run commands

                # 1. Modify setup to create symlink: output_dir -> output_dir-{jobid}
                original_setup = job_run_info["setup"] or ""
                skypilot_mount_dir = f"{user_provided_output_dir_symlinked_to_real}-{job_id}"  # This is what Skypilot will mount to
                symlink_setup = f"rm -rf {user_provided_output_dir_symlinked_to_real}; ln -sf {skypilot_mount_dir} {user_provided_output_dir_symlinked_to_real}"

                if original_setup:
                    modified_setup = f"({original_setup}); ({symlink_setup})"
                else:
                    modified_setup = symlink_setup

                # 2. Modify run command to cleanup symlink after job completes
                original_run = job_run_info["run"]
                modified_run = f"({original_run}); rm -rf {user_provided_output_dir_symlinked_to_real}"

                logger.info("OUTPUT_DIR_ALGORITHM: Directory configuration", user_requested_dir=user_provided_output_dir_symlinked_to_real, skypilot_mount_dir=skypilot_mount_dir, bucket_name=bucket_name)

                # Stream output from unified worker (force new cluster)
                launch_worker_cmd = ["python3", "-u", "api/utils/adviser_run_launch_worker.py",
                      modified_run, modified_setup,
                      job_run_info["work_dir"],
                      cluster_info["cloud"], cluster_info["instance_type"],
                      cluster_info["region"], cluster_info["name"],
                      skypilot_mount_dir, bucket_name,
                      "true", str(job_id), "true"]

                # Add image_id if provided for new cluster creation
                if job_run_info.get('image_id'):
                    launch_worker_cmd.append(job_run_info['image_id'])

                logger.info("DEBUG: Launch worker command", launch_worker_cmd=launch_worker_cmd)
                logger.info("DEBUG: Mount and bucket configuration", mount_dir=mount_dir, bucket_name=bucket_name)

                # Add headers to prevent premature timeout
                try:
                    response = StreamingHttpResponse(
                        create_worker_stream(launch_worker_cmd, job_id, cluster_info['id'], is_new_cluster=True),
                        content_type='text/plain'
                    )
                    # Prevent proxy/nginx buffering and timeouts
                    response['Cache-Control'] = 'no-cache, no-transform'
                    response['X-Accel-Buffering'] = 'no'
                    return response
                except Exception as e:
                    logger.error("Failed to create streaming response", error=str(e))
                    # Reset cluster status since streaming response failed
                    try:
                        cluster_service.update_cluster_status(cluster_info['id'], "DELETED")
                        logger.info("Reset cluster status to DELETED due to streaming response failure", cluster_id=cluster_info['id'])
                    except Exception as reset_error:
                        logger.error("Failed to reset cluster status after streaming failure", error=str(reset_error))
                    return Response({"message": "Failed to create streaming response", "status": "error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            # Unified execution path for both new and existing clusters
            # Mark cluster as INUSE (for both new and existing clusters)
            try:
                cluster_info = cluster_service.get_cluster_by_id(job_run_info['cluster_id'])
                if cluster_info['status'] != "READY":
                    logger.error("Cluster is not ready", cluster_id=job_run_info['cluster_id'])
                    return Response({"message": "Cluster is not ready", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)
                logger.info("Cluster info retrieved", cluster_info=cluster_info)
            except Exception as e:
                logger.error("Failed to get cluster info for execution", cluster_id=job_run_info['cluster_id'], error=str(e), user_id=user_id, endpoint="/api/v1/adviser/run", method="POST")
                return Response({"message": "Failed to get cluster info", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)

            # Mark cluster as INUSE
            try:
                cluster_service.update_cluster_status(job_run_info['cluster_id'], "INUSE")
                logger.info("Cluster status updated to INUSE", cluster_id=job_run_info['cluster_id'])
            except Exception as e:
                logger.error("Failed to update cluster status to INUSE", cluster_id=job_run_info['cluster_id'], error=str(e))
                return Response({"message": "Failed to update cluster status", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)

            # Create job record in the local database
            try:
                job = job_service.create_job(
                    user_id=user_id,
                    run=job_run_info["run"],
                    work_dir=job_run_info["work_dir"],
                    setup=job_run_info["setup"],
                    mount=job_run_info["mount"],
                    cloud=cluster_info["cloud"],
                    cluster_id=job_run_info["cluster_id"]
                )
                logger.info("Job created", job=job)
                job_id = job["id"]
            except Exception as e:
                logger.error("Failed to create job", cluster_id=job_run_info['cluster_id'], error=str(e))
                # Reset cluster status back to READY since job creation failed
                try:
                    cluster_service.update_cluster_status(job_run_info['cluster_id'], "READY")
                    logger.info("Reset cluster status back to READY due to job creation failure", cluster_id=job_run_info['cluster_id'])
                except Exception as reset_error:
                    logger.error("Failed to reset cluster status", error=str(reset_error))
                return Response({"message": "Failed to create job", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)

            # Save the uploaded zip file
            zip_file = request.FILES['zip_file']
            zip_file_path = f"{WORK_DIR_UPLOADS_DIR}/{cluster_info['name']}_job_{job_id}_workdir_{zip_file.name}"
            default_storage.save(zip_file_path, ContentFile(zip_file.read()))

            # Unzip the file and rename the unzipped folder to {cluster_name}_job_{job_id}_workdir
            folder_name = f"{cluster_info['name']}_job_{job_id}"
            unzip_and_rename(zip_file_path, folder_name)

            # Get the path to the unzipped folder
            unzipped_folder_path = f"{WORK_DIR_UPLOADS_DIR}/{folder_name}_workdir"
            job_run_info['work_dir'] = unzipped_folder_path

            # Always create a bucket for job output - default to "output" if no mount specified
            mount_dir = job_run_info["mount"] if job_run_info["mount"] != "" else "output"

            # Clean mount directory from workdir to prevent mount conflicts
            mount_path_in_workdir = f"{unzipped_folder_path}/{mount_dir}"
            if os.path.exists(mount_path_in_workdir):
                import shutil
                shutil.rmtree(mount_path_in_workdir)
                logger.info("Cleaned mount directory to prevent mount conflicts", mount_path=mount_path_in_workdir)
            logger.info("DEBUG: Mount configuration (exec)", job_run_info_mount=job_run_info['mount'], mount_dir=mount_dir)

            # Implement output directory algorithm: use output_dir-{jobid} pattern
            user_provided_output_dir_symlinked_to_real = mount_dir

            # Keep original bucket naming - only change the mount directory
            if cluster_info["cloud"] == "aws":
                bucket_name = f"adviser-{aws_credentials['accessKeyId']}-c{job_run_info['cluster_id']}-j{job_id}".lower()
            elif cluster_info["cloud"] == "azure":
                client_hash = hashlib.sha256(azure_credentials['azureClientId'].encode()).hexdigest()[:10]  # 10 hex chars
                bucket_name = f"adv{client_hash}c{job_run_info['cluster_id']}j{job_id}"[:24].lower()

            # Update bucket name in local database
            try:
                job_service.update_job_bucket_name(job_id, bucket_name)
                logger.info("Bucket name updated in local database")
            except Exception as e:
                logger.error("Failed to update bucket name", job_id=job_id, error=str(e))

            # Implement output directory algorithm: modify setup and run commands
            skypilot_mount_dir = f"{user_provided_output_dir_symlinked_to_real}-{job_id}"  # This is what Skypilot will mount to
            symlink_setup = f"rm -rf {user_provided_output_dir_symlinked_to_real}; ln -sf {skypilot_mount_dir} {user_provided_output_dir_symlinked_to_real}"
            cleanup_run = f"rm -rf {user_provided_output_dir_symlinked_to_real}"

            logger.info("OUTPUT_DIR_ALGORITHM: Directory configuration", user_requested_dir=user_provided_output_dir_symlinked_to_real, skypilot_mount_dir=skypilot_mount_dir, bucket_name=bucket_name)

            # Stream output from unified worker (use existing cluster)
            # Combine setup, symlink creation, run commands, and cleanup using bash subshells
            if job_run_info['setup'] and job_run_info['setup'].strip():
                setup_and_run_cmd = f"( {job_run_info['setup']} ); ( {symlink_setup} ) && ( {job_run_info['run']} ); {cleanup_run}"
            else:
                setup_and_run_cmd = f"( {symlink_setup} ) && ( {job_run_info['run']} ); {cleanup_run}"
            unified_worker_cmd = ["python3", "-u", "api/utils/adviser_run_launch_worker.py",
                    setup_and_run_cmd, "", job_run_info["work_dir"],
                    cluster_info["cloud"], cluster_info["instance_type"],
                    cluster_info["region"], cluster_info["name"],
                    skypilot_mount_dir, bucket_name,
                    "false", str(job_id), "false"]

            # Note: image_id is not passed for existing clusters since the cluster's image is already determined

            # Add headers to prevent premature timeout
            try:
                response = StreamingHttpResponse(
                    create_worker_stream(unified_worker_cmd, job_id, cluster_info["id"], is_new_cluster=False),
                    content_type='text/plain'
                )
                # Prevent proxy/nginx buffering and timeouts
                response['Cache-Control'] = 'no-cache, no-transform'
                response['X-Accel-Buffering'] = 'no'
                return response
            except Exception as e:
                logger.error("Failed to create streaming response", error=str(e))
                # Reset cluster status since streaming response failed (existing clusters go back to READY)
                try:
                    cluster_service.update_cluster_status(cluster_info["id"], "READY")
                    logger.info("Reset cluster status to READY due to streaming response failure", cluster_id=cluster_info['id'])
                except Exception as reset_error:
                    logger.error("Failed to reset cluster status after streaming failure", error=str(reset_error))
                return Response({"message": "Failed to create streaming response", "status": "error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
