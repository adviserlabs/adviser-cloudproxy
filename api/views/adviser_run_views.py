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
                    "run_command": "python train.py",
                    "zip_file": "binary file content",
                    "work_dir": "/workdir",
                    "mount": "/data",
                    "bucket_name": "my-bucket",
                    "clean": "true",
                    "force_create": "true"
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
            # Get AWS credentials from local service
            try:
                user_id = get_user_id_from_request(request)
                aws_credentials = aws_service.get_aws_credentials(user_id)
                logger.info(f"AWS credentials: {aws_credentials}")
            except Exception as e:
                logger.error(f"Failed to get AWS credentials: {str(e)}")
                return Response({"error": "Failed to get AWS credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            # Get Azure credentials from local service
            try:
                azure_credentials = azure_service.get_azure_credentials(user_id)
            except Exception as e:
                logger.error(f"Failed to get Azure credentials: {str(e)}")
                return Response({"error": "Failed to get Azure credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            env_vars = {"AWS_ACCESS_KEY_ID": aws_credentials['accessKeyId'],
                        "AWS_SECRET_ACCESS_KEY": aws_credentials['secretAccessKey'],
                        "AWS_SESSION_TOKEN": aws_credentials['sessionToken'],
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
                        "ACCESS_TOKEN": str(request.auth),
                        "SKYPILOT_MINIMIZE_LOGGING": settings.SKYPILOT_MINIMIZE_LOGGING,
                        "SKYPILOT_DEBUG": settings.SKYPILOT_DEBUG,
                        "PYTHONUNBUFFERED": "1",
                        }
            def create_worker_stream(worker_cmd, job_id, cluster_id, clean=False):
                """Create a streaming response for worker execution with status tracking"""
                def worker_stream():
                    process = subprocess.Popen(
                        worker_cmd,
                        env={**os.environ, **env_vars},
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        universal_newlines=True,
                        bufsize=1
                    )

                    # Update job status to RUNNING once worker process starts successfully
                    try:
                        job_service.update_job_status(job_id, "RUNNING")
                        logger.info(f"Job status updated to RUNNING for {job_id}")
                    except Exception as e:
                        logger.error(f"Failed to update job status to RUNNING for {job_id}: {str(e)}")

                    # Start a thread to monitor process completion
                    def monitor_process():
                        exit_code = process.wait()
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
                            import time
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

                        # Update cluster status
                        if clean:
                            cluster_status = "DELETED"
                        else:
                            cluster_status = "READY"

                        try:
                            cluster_service.update_cluster_status(cluster_id, cluster_status)
                            logger.info(f"Cluster status updated to {cluster_status} for {cluster_id}")
                        except Exception as e:
                            logger.error(f"Failed to update cluster status to {cluster_status} for {cluster_id}: {str(e)}")

                    Thread(target=monitor_process, daemon=True).start()

                    for line in process.stdout:
                        filtered_line = filter_subprocess_output_regex(line)
                        if filtered_line.strip():

                            # Replace SkyPilot job ID with Adviser job ID format
                            import re
                            job_id_pattern = r"Job submitted, ID: (\d+)"
                            match = re.search(job_id_pattern, filtered_line)
                            if match:
                                skypilot_job_id = match.group(1)
                                filtered_line = re.sub(job_id_pattern, f"Job submitted, ID: Adviser-{job_id}", filtered_line)
                                logger.info(f"Replaced SkyPilot job ID {skypilot_job_id} with Adviser-{job_id}")

                            yield f"{filtered_line.strip()}\n"

                return worker_stream()

            if (job_run_info["force_create"]):
                logger.info("Force creating cluster")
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

                # Stream output from unified worker (force new cluster)
                launch_worker_cmd = ["python3", "-u", "api/utils/adviser_run_launch_worker.py",
                      job_run_info["run"], job_run_info["setup"],
                      job_run_info["work_dir"],
                      cluster_info["cloud"], cluster_info["instance_type"],
                      cluster_info["region"], cluster_info["name"],
                      mount_dir, bucket_name,
                      str(job_run_info["clean"]), str(job_id), "true"]

                logger.info(f"DEBUG: Launch worker command: {launch_worker_cmd}")
                logger.info(f"DEBUG: mount_dir='{mount_dir}', bucket_name='{bucket_name}'")

                return StreamingHttpResponse(
                    create_worker_stream(launch_worker_cmd, job_id, cluster_info['id'],
                                       clean=job_run_info["clean"].lower() == "true"),
                    content_type='text/plain'
                )

            # Get cluster info from local database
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

            # Stream output from unified worker (use existing cluster)
            # Combine setup and run commands using bash subshells
            setup_and_run_cmd = f"( {job_run_info['setup']} ) && ( {job_run_info['run']} )"
            unified_worker_cmd = ["python3", "-u", "api/utils/adviser_run_launch_worker.py",
                    setup_and_run_cmd, "", job_run_info["work_dir"],
                    cluster_info["cloud"], cluster_info["instance_type"],
                    cluster_info["region"], cluster_info["name"],
                    mount_dir, bucket_name,
                    "false", str(job_id), "false"]

            return StreamingHttpResponse(
                create_worker_stream(unified_worker_cmd, job_id, cluster_info["id"]),
                content_type='text/plain'
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
