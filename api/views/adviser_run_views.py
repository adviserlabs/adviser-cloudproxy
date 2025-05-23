from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from api.serializers import AdviserRunSerializer
from api.utils.logger import LoggerSingleton, filter_subprocess_output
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
from ..utils.store_utils import add_store_with_retries
import hashlib
import base64
from ..services import aws_service, azure_service, cluster_service, job_service
from ..utils import get_user_id_from_request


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
                        "ACCESS_TOKEN": str(request.auth),
                        }
            def on_process_complete(exit_code, cluster_id, job_id, clean=False):
                logger.info(f"Job completed for {job_id}")
                if exit_code != 0:
                    new_status = "ERROR"
                    logger.info(f"Job failed with exit code {exit_code}")
                else:
                    new_status = "COMPLETED"
                # Update the job status in local database
                try:
                    job_service.update_job_status(job_id, new_status)
                    logger.info(f"Job status updated to {new_status} for {job_id}")
                except Exception as e:
                    logger.error(f"Failed to update job status to {new_status} for {job_id}: {str(e)}")
                
                # Mark cluster as READY or DELETED
                if clean: 
                    new_status = "DELETED"
                else:
                    new_status = "READY"
                    
                try:
                    cluster_service.update_cluster_status(cluster_id, new_status)
                    logger.info(f"Cluster status updated to {new_status} for {cluster_id}")
                except Exception as e:
                    logger.error(f"Failed to update cluster status to {new_status} for {cluster_id}: {str(e)}")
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

                # Save the uploaded zip file
                zip_file = request.FILES['zip_file']
                zip_file_path = f"{WORK_DIR_UPLOADS_DIR}/{cluster_name}_workdir_{zip_file.name}"
                default_storage.save(zip_file_path, ContentFile(zip_file.read()))

                # Unzip the file and rename the unzipped folder to {cluster_name}_workdir
                unzip_and_rename(zip_file_path, cluster_name)

                # Get the path to the unzipped folder
                unzipped_folder_path = f"{WORK_DIR_UPLOADS_DIR}/{cluster_name}_workdir"
                job_run_info['work_dir'] = unzipped_folder_path

                # Create a job record in the local database
                try:
                    job = job_service.create_job(
                        user_id=user_id,
                        run=job_run_info["run"],
                        work_dir=job_run_info["work_dir"],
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

                if job_run_info["mount"] != "":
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

                # Stream output from worker that provisions a new cluster and runs a command on it
                def log_launch_worker_stream():
                    process = subprocess.Popen(
                      ["python3", "-u", "api/utils/adviser_run_launch_worker.py",
                      job_run_info["run"], job_run_info["setup"], 
                      job_run_info["work_dir"], 
                      cluster_info["cloud"], cluster_info["instance_type"],
                      cluster_info["region"], cluster_info["name"],
                      job_run_info["mount"], bucket_name,
                      str(job_run_info["clean"]), str(job_id)],  
                      env={**os.environ, **env_vars},
                      stdout=subprocess.PIPE,
                      stderr=subprocess.STDOUT,
                      text=True,
                      bufsize=1
                    )
                    # Start a thread to monitor process completion
                    def monitor_process():
                        exit_code = process.wait()
                        on_process_complete(exit_code, cluster_info['id'], job_id, clean=job_run_info["clean"].lower() == "true")
                    
                    Thread(target=monitor_process, daemon=True).start()

                    for line in process.stdout:
                        if filter_subprocess_output(line):
                            yield f"{line.strip()}\n"

                return StreamingHttpResponse(log_launch_worker_stream(), content_type='text/plain')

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
            zip_file_path = f"{WORK_DIR_UPLOADS_DIR}/job_{job_id}_workdir_{zip_file.name}"
            default_storage.save(zip_file_path, ContentFile(zip_file.read()))

            # Unzip the file and rename the unzipped folder to {cluster_info['name']}_workdir
            unzip_and_rename(zip_file_path, f"job_{job_id}")

            # Get the path to the unzipped folder
            unzipped_folder_path = f"{WORK_DIR_UPLOADS_DIR}/job_{job_id}_workdir"
            job_run_info['work_dir'] = unzipped_folder_path

            if job_run_info["mount"] != "":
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
            
            # Stream output from worker that executes a command on an existing cluster
            # Combine setup and run commands using bash subshells
            setup_and_run_cmd = f"( {job_run_info['setup']} ) && ( {job_run_info['run']} )"
            def log_exec_worker_stream():
                process = subprocess.Popen(
                    ["python3", "-u", "api/utils/adviser_run_exec_worker.py",
                    setup_and_run_cmd, job_run_info["work_dir"],
                    cluster_info["cloud"], cluster_info["instance_type"],
                    cluster_info["region"], cluster_info["name"],
                    job_run_info["mount"], bucket_name,
                    "false", str(job_id)],
                    env={**os.environ, **env_vars},
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1
                )
                # Start a thread to monitor process completion
                def monitor_process():
                    exit_code = process.wait()
                    on_process_complete(exit_code, cluster_info["id"], job_id)
                
                Thread(target=monitor_process, daemon=True).start()

                for line in process.stdout:
                    if filter_subprocess_output(line):
                        yield f"{line.strip()}\n"
            return StreamingHttpResponse(log_exec_worker_stream(), content_type='text/plain')
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
