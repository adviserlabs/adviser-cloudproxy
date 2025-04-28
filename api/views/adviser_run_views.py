from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from api.serializers import AdviserRunSerializer
from api.utils.logger import LoggerSingleton
from rest_framework import status
from django.http import StreamingHttpResponse
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiExample
from drf_spectacular.types import OpenApiTypes
from threading import Thread
import os
import requests
import subprocess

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
                    "run_command": "python train.py",
                    "zip_file": "binary file content",
                    "work_dir": "/workdir",
                    "aws_access_key_id": "AKIAXXXXXXXXXX",
                    "aws_secret_access_key": "XXXXXXXXXXXXXXXX",
                    "aws_session_token": "XXXXXXXXXXXXXXXX",
                    "mount": "/data",
                    "bucket_name": "my-bucket"
                }
            )
        ]
    )
    def post(self, request):
        serializer = AdviserRunSerializer(data=request.data)
        if serializer.is_valid():
            job_run_info = serializer.validated_data
            if (job_run_info["force_create"]):
                logger.info("Force creating cluster")
                # TODO: this should just create a cluster first
                return Response({"message": "Sorry, force-create is not yet implemented", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)
            logger = LoggerSingleton.get_logger()
            logger.info(f"Job run info: {job_run_info}")
            BACKEND_URL = os.environ.get("BACKEND_URL", "https://api.adviser.sh")

            # Get aws credentials from the backend
            aws_credentials_url = f"{BACKEND_URL}/api/v1/access-key"
            response = requests.get(aws_credentials_url, headers={"Authorization": f"Bearer {request.auth}"})
            aws_credentials = response.json()
            logger.info(f"AWS credentials: {aws_credentials}")

            env_vars = {"AWS_ACCESS_KEY_ID": aws_credentials["accessKeyId"], 
                        "AWS_SECRET_ACCESS_KEY": aws_credentials["secretAccessKey"],
                        "AWS_SESSION_TOKEN": aws_credentials["sessionToken"]
                        }

            # Get cluster info from the backend
            cluster_info_url = f"{BACKEND_URL}/api/v1/users/clusters/{job_run_info['cluster_id']}"
            response = requests.get(cluster_info_url, headers={"Authorization": f"Bearer {request.auth}"})
            if response.status_code != 200:
                logger.error(f"Failed to get cluster info for {job_run_info['cluster_id']}")
                return Response({"message": "Failed to get cluster info", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)
            cluster_info = response.json()['cluster']
            logger.info(f"Cluster info: {cluster_info}")

            # Create job record in the database
            response = requests.post(f"{BACKEND_URL}/api/v1/jobs", json={
                "setup": cluster_info["setup"],
                "run": job_run_info["run"],
                "workDir": job_run_info["work_dir"],
                "mount": job_run_info["mount"],
                "cloud": cluster_info["cloud"],
                "clusterId": job_run_info["cluster_id"]
            }, headers={
                "Authorization": f"Bearer {request.auth}"
            })
            if response.status_code != 200:
                logger.error(f"Failed to create job for {job_run_info['cluster_id']}")
                return Response({"message": "Failed to create job", "status": "error"}, status=status.HTTP_400_BAD_REQUEST)
            logger.info(f"Job created: {response.json()}")
            job_id = response.json()["job"]["id"]

            # TODO: Need to update Cluster Status to INUSE at start, then READY at completion of job!

            def on_process_complete():
                logger.info(f"Job completed for {job_id}")
                  
                # Update the job status to 'COMPLETED' via PATCH request
                job_status_url = f"{BACKEND_URL}/api/v1/jobs/{job_id}/status"
                response = requests.patch(
                    job_status_url,
                    json={"status": "COMPLETED"},
                    headers={
                        "Authorization": f"Bearer {request.auth}"
                    }
                )
                logger.info(f"Job status updated to COMPLETED for {job_id}")
                if response.status_code != 200:
                    logger.error(f"Failed to update job status to COMPLETED for {job_id}")
            
            def log_stream():
                process = subprocess.Popen(
                    ["python3", "-u", "api/utils/adviser_run_exec_worker.py",
                    job_run_info["run"], job_run_info["work_dir"], 
                    cluster_info["cloud"], cluster_info["instance_type"],
                    cluster_info["region"], cluster_info["name"],
                    job_run_info["mount"], job_run_info["bucket_name"]],
                    env={**os.environ, **env_vars},
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1
                )
                # Start a thread to monitor process completion
                def monitor_process():
                    process.wait()
                    on_process_complete()
                
                Thread(target=monitor_process, daemon=True).start()

                for line in process.stdout:
                    yield f"{line.strip()}\n"
            return StreamingHttpResponse(log_stream(), content_type='text/plain')
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
