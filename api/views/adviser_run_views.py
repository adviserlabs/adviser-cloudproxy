from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from api.serializers import AdviserRunSerializer
from api.utils.logger import LoggerSingleton, filter_subprocess_output_regex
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
            logger = LoggerSingleton.get_logger()
            job_run_info = serializer.validated_data
            logger.info(f"Job run info: {job_run_info}")
            logger.info(f"Raw request data: {request.data}")  # Debug what client is sending

            user_id = get_user_id_from_request(request)

            # Determine cloud provider early to fetch appropriate credentials
            cloud_provider = None
            cluster_info = None
            if "cluster_id" in job_run_info and job_run_info["cluster_id"]:
                # Get cloud provider from existing cluster
                try:
                    cluster_info = cluster_service.get_cluster_by_id(job_run_info['cluster_id'])
                    cloud_provider = cluster_info['cloud']
                    logger.info(f"Using existing cluster {job_run_info['cluster_id']} with cloud provider: {cloud_provider}")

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
                        logger.warning(f"Using existing cluster {job_run_info['cluster_id']} - ignoring client-provided values: {', '.join(overridden_fields)}")

                except Exception as e:
                    logger.error(f"Failed to get cluster info for {job_run_info['cluster_id']}: {str(e)}")
                    return Response({"message": "Failed to get cluster info", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)
            else:
                # Use cloud provider from request for new cluster
                cloud_provider = job_run_info.get('cloud')
                logger.info(f"Creating new cluster with cloud provider: {cloud_provider}")

            # Get credentials based on cloud provider
            aws_credentials = None
            azure_credentials = None

            if cloud_provider == 'aws':
                try:
                    aws_credentials = aws_service.get_aws_credentials(user_id)
                    logger.info(f"AWS credentials retrieved for cloud provider: {cloud_provider}")
                except Exception as e:
                    logger.error(f"Failed to get AWS credentials: {str(e)}")
                    return Response({"error": "Failed to get AWS credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            elif cloud_provider == 'azure':
                try:
                    azure_credentials = azure_service.get_azure_credentials(user_id)
                    logger.info(f"Azure credentials retrieved for cloud provider: {cloud_provider}")
                except Exception as e:
                    logger.error(f"Failed to get Azure credentials: {str(e)}")
                    return Response({"error": "Failed to get Azure credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            else:
                logger.error(f"Unsupported cloud provider: {cloud_provider}")
                return Response({"error": f"Unsupported cloud provider: {cloud_provider}"}, status=status.HTTP_400_BAD_REQUEST)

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
                            logger.info(f"Starting worker process (attempt {retry_count + 1}/{max_retries + 1})")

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
                                    logger.info(f"Job status updated to RUNNING for {job_id}")
                                except Exception as e:
                                    logger.error(f"Failed to update job status to RUNNING for {job_id}: {str(e)}")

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
                                logger.info(f"Job completed for {job_id} with exit code: {exit_code}")

                                # Update job status based on exit code
                                if exit_code != 0:
                                    job_status = "FAIL"
                                    logger.info(f"Job failed with exit code {exit_code}")
                                else:
                                    job_status = "SUCCESS"
                                    logger.info(f"Job succeeded with exit code {exit_code}")

                                logger.info(f"Attempting to update job {job_id} status to {job_status}")
                                try:
                                    result = job_service.update_job_status(job_id, job_status)
                                    logger.info(f"Job status update result for {job_id}: {result}")
                                    logger.info(f"Job status successfully updated to {job_status} for {job_id}")

                                    # Double-check by reading the job back
                                    time.sleep(0.5)  # Brief delay to ensure persistence
                                    try:
                                        from ..utils import get_user_id_from_request
                                        # We don't have user_id here, so let's get job without user validation
                                        from sqlalchemy import text
                                        from ..services.database import get_db
                                        db = next(get_db())
                                        verify_query = text("SELECT status FROM job WHERE id = :job_id")
                                        verify_result = db.execute(verify_query, {"job_id": job_id}).fetchone()
                                        actual_status = verify_result.status if verify_result else "NOT_FOUND"
                                        logger.info(f"VERIFICATION: Job {job_id} actual status in DB: '{actual_status}'")
                                        db.close()
                                    except Exception as verify_error:
                                        logger.error(f"Failed to verify job status: {str(verify_error)}")

                                except Exception as e:
                                    logger.error(f"Failed to update job status to {job_status} for {job_id}: {str(e)}")
                                    logger.error(f"Exception details: {e.__class__.__name__}: {str(e)}")
                                    import traceback
                                    logger.error(f"Traceback: {traceback.format_exc()}")

                                # Set cluster status based on whether it's new or existing
                                if is_new_cluster:
                                    # New clusters get cleaned up by SkyPilot (down=clean)
                                    cluster_status = "DELETED"
                                    logger.info(f"Marking new cluster as DELETED (SkyPilot will handle cleanup)")
                                else:
                                    # Existing clusters should be returned to READY status for reuse
                                    cluster_status = "READY"
                                    logger.info(f"Returning existing cluster to READY status for reuse")

                                try:
                                    cluster_service.update_cluster_status(cluster_id, cluster_status)
                                    logger.info(f"Cluster status updated to {cluster_status} for {cluster_id}")
                                except Exception as e:
                                    logger.error(f"Failed to update cluster status to {cluster_status} for {cluster_id}: {str(e)}")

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
                                        logger.info(f"Replaced SkyPilot job ID {skypilot_job_id} with Adviser-{job_id}")

                                    yield f"{filtered_line.strip()}\n"

                            # Check if we got a definitive completion message
                            output_text = " ".join(output_lines)
                            has_definitive_message = any(msg in output_text for msg in definitive_messages)

                            # Wait a bit for process to complete
                            time.sleep(2.0)

                            if process_completed or has_definitive_message:
                                logger.info(f"Worker process completed successfully (process_completed={process_completed}, has_definitive_message={has_definitive_message})")
                                return  # Success - exit retry loop
                            else:
                                logger.warning(f"Stream ended without definitive completion message. Output lines: {len(output_lines)}")
                                logger.warning(f"Last few lines: {output_lines[-5:] if len(output_lines) >= 5 else output_lines}")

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
                                    logger.error(f"Max retries ({max_retries}) reached. Giving up.")
                                    yield f"ERROR: Stream terminated without completion after {max_retries + 1} attempts\n"
                                    return

                                # Calculate exponential backoff delay
                                delay = 0.5 * (2 ** retry_count)  # 0.5s, 1s, 2s, 4s, 8s, etc.
                                logger.info(f"Retrying in {delay} seconds (attempt {retry_count + 1}/{max_retries + 1})")
                                yield f"INFO: Stream ended prematurely, retrying in {delay} seconds...\n"
                                time.sleep(delay)
                                retry_count += 1

                        except Exception as e:
                            logger.error(f"Worker process failed with exception: {str(e)}")
                            if retry_count >= max_retries:
                                logger.error(f"Max retries ({max_retries}) reached after exception. Giving up.")
                                yield f"ERROR: Worker process failed after {max_retries + 1} attempts: {str(e)}\n"
                                return

                            # Calculate exponential backoff delay
                            delay = 0.5 * (2 ** retry_count)
                            logger.info(f"Retrying after exception in {delay} seconds (attempt {retry_count + 1}/{max_retries + 1})")
                            yield f"INFO: Process failed with exception, retrying in {delay} seconds...\n"
                            time.sleep(delay)
                            retry_count += 1

                return worker_stream()

            # Determine cluster strategy: specific cluster ID, find available, or create new
            create_new_cluster = False

            if "cluster_id" in job_run_info and job_run_info["cluster_id"]:
                # Case 1: Specific cluster ID provided - use that cluster (already retrieved above)
                logger.info(f"Using specified cluster ID: {job_run_info['cluster_id']}")
                if cluster_info['status'] != "READY":
                    logger.error(f"Cluster {job_run_info['cluster_id']} is not ready (status: {cluster_info['status']})")
                    return Response({"message": f"Cluster {job_run_info['cluster_id']} is not ready", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)
                logger.info(f"Using existing cluster: {cluster_info}")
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
                        logger.info(f"Found suitable existing cluster: {suitable_cluster['id']}")
                        cluster_info = suitable_cluster
                    else:
                        # Case 3: No suitable cluster found - create new one
                        logger.info("No suitable cluster found, creating new cluster")
                        create_new_cluster = True
                except Exception as e:
                    logger.error(f"Error looking for available clusters: {str(e)}")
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
                    logger.info(f"Cluster to be created: {cluster_info}")
                    cluster_name = cluster_info['name']
                    cluster_id = cluster_info['id']
                except Exception as e:
                    logger.error(f"Failed to create cluster: {str(e)}")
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
                    logger.error(f"Failed to create job for {cluster_id}: {str(e)}")
                    # Mark cluster as DELETED
                    try:
                        cluster_service.update_cluster_status(cluster_id, "DELETED")
                    except Exception as delete_error:
                        logger.error(f"Failed to update cluster status to DELETED for {cluster_id}: {str(delete_error)}")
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

                # Always create a bucket for job output - default to "output" if no mount specified
                mount_dir = job_run_info["mount"] if job_run_info["mount"] != "" else "output"

                # Clean mount directory from workdir to prevent mount conflicts
                mount_path_in_workdir = f"{unzipped_folder_path}/{mount_dir}"
                if os.path.exists(mount_path_in_workdir):
                    import shutil
                    shutil.rmtree(mount_path_in_workdir)
                    logger.info(f"Cleaned mount directory {mount_path_in_workdir} to prevent mount conflicts")

                # Update job record with the correct work_dir path
                try:
                    job_service.update_job_work_dir(job_id, job_run_info["work_dir"])
                except Exception as e:
                    logger.error(f"Failed to update job work_dir for {job_id}: {str(e)}")

                logger.info(f"DEBUG: Mount configuration - job_run_info['mount']: '{job_run_info['mount']}', mount_dir: '{mount_dir}'")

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
                    logger.error(f"Failed to update bucket name for job {job_id}: {str(e)}")

                # Implement output directory algorithm: modify setup and run commands
                
                # 1. Modify setup to create symlink: output_dir -> output_dir-{jobid}
                original_setup = job_run_info["setup"] or ""
                skypilot_mount_dir = f"{user_provided_output_dir_symlinked_to_real}-{job_id}"  # This is what Skypilot will mount to
                symlink_setup = f"ln -sf {skypilot_mount_dir} {user_provided_output_dir_symlinked_to_real}"
                
                if original_setup:
                    modified_setup = f"({original_setup}); ({symlink_setup})"
                else:
                    modified_setup = symlink_setup
                
                # 2. Modify run command to cleanup symlink after job completes
                original_run = job_run_info["run"]
                modified_run = f"({original_run}); rm -rf {user_provided_output_dir_symlinked_to_real}"
                
                logger.info(f"OUTPUT_DIR_ALGORITHM: User requested dir: '{user_provided_output_dir_symlinked_to_real}', Skypilot mount dir: '{skypilot_mount_dir}', Bucket: '{bucket_name}'")
                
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

                logger.info(f"DEBUG: Launch worker command: {launch_worker_cmd}")
                logger.info(f"DEBUG: mount_dir='{mount_dir}', bucket_name='{bucket_name}'")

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
                    logger.error(f"Failed to create streaming response: {str(e)}")
                    # Reset cluster status since streaming response failed
                    try:
                        cluster_service.update_cluster_status(cluster_info['id'], "DELETED")
                        logger.info(f"Reset cluster {cluster_info['id']} status to DELETED due to streaming response failure")
                    except Exception as reset_error:
                        logger.error(f"Failed to reset cluster status after streaming failure: {str(reset_error)}")
                    return Response({"message": "Failed to create streaming response", "status": "error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            # Unified execution path for both new and existing clusters
            # Mark cluster as INUSE (for both new and existing clusters)
            try:
                cluster_info = cluster_service.get_cluster_by_id(job_run_info['cluster_id'])
                if cluster_info['status'] != "READY":
                    logger.error(f"Cluster {job_run_info['cluster_id']} is not ready")
                    return Response({"message": "Cluster is not ready", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)
                logger.info(f"Cluster info: {cluster_info}")
            except Exception as e:
                logger.error(f"Failed to get cluster info for {job_run_info['cluster_id']}: {str(e)}")
                return Response({"message": "Failed to get cluster info", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)

            # Mark cluster as INUSE
            try:
                cluster_service.update_cluster_status(job_run_info['cluster_id'], "INUSE")
                logger.info(f"Cluster status updated to INUSE for {job_run_info['cluster_id']}")
            except Exception as e:
                logger.error(f"Failed to update cluster status to INUSE for {job_run_info['cluster_id']}: {str(e)}")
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
                logger.info(f"Job created: {job}")
                job_id = job["id"]
            except Exception as e:
                logger.error(f"Failed to create job for {job_run_info['cluster_id']}: {str(e)}")
                # Reset cluster status back to READY since job creation failed
                try:
                    cluster_service.update_cluster_status(job_run_info['cluster_id'], "READY")
                    logger.info(f"Reset cluster {job_run_info['cluster_id']} status back to READY due to job creation failure")
                except Exception as reset_error:
                    logger.error(f"Failed to reset cluster status: {str(reset_error)}")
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
                logger.info(f"Cleaned mount directory {mount_path_in_workdir} to prevent mount conflicts")
            logger.info(f"DEBUG: Mount configuration (exec) - job_run_info['mount']: '{job_run_info['mount']}', mount_dir: '{mount_dir}'")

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
                logger.error(f"Failed to update bucket name for job {job_id}: {str(e)}")

            # Implement output directory algorithm: modify setup and run commands
            skypilot_mount_dir = f"{user_provided_output_dir_symlinked_to_real}-{job_id}"  # This is what Skypilot will mount to
            symlink_setup = f"ln -sf {skypilot_mount_dir} {user_provided_output_dir_symlinked_to_real}"
            cleanup_run = f"rm -rf {user_provided_output_dir_symlinked_to_real}"
            
            logger.info(f"OUTPUT_DIR_ALGORITHM: User requested dir: '{user_provided_output_dir_symlinked_to_real}', Skypilot mount dir: '{skypilot_mount_dir}', Bucket: '{bucket_name}'")
            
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
                logger.error(f"Failed to create streaming response: {str(e)}")
                # Reset cluster status since streaming response failed (existing clusters go back to READY)
                try:
                    cluster_service.update_cluster_status(cluster_info["id"], "READY")
                    logger.info(f"Reset cluster {cluster_info['id']} status to READY due to streaming response failure")
                except Exception as reset_error:
                    logger.error(f"Failed to reset cluster status after streaming failure: {str(reset_error)}")
                return Response({"message": "Failed to create streaming response", "status": "error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
