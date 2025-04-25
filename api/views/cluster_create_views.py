from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from django.http import StreamingHttpResponse
from ..serializers import ClusterCreateSerializer
from ..utils.logger import LoggerSingleton
from ..utils.pool_runner import run_with_env_to_file_cluster_create
from ..utils.file_utils import unzip_and_rename
from .. import process_pool
import uuid
import os
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from ..utils.constants import WORK_DIR_UPLOADS_DIR
import subprocess
from threading import Thread
import requests

from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiExample
from drf_spectacular.types import OpenApiTypes

class ClusterCreateView(APIView):
    """
    Create a new cloud cluster.

    This endpoint creates a new cluster in the specified cloud provider with the given configuration.
    """
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ClusterCreateSerializer,
        responses={200: OpenApiTypes.STR},
        description="Create a new cloud cluster with the specified configuration",
        examples=[
            OpenApiExample(
                "Create AWS Cluster",
                value={
                    "cloud": "aws",
                    "region": "us-west-2",
                    "instance_type": "p3.2xlarge",
                    "work_dir": "/workdir",
                    "setup": "pip install -r requirements.txt",
                    "zip_file": "binary file content"
                }
            )
        ]
    )
    def post(self, request):
        serializer = ClusterCreateSerializer(data=request.data)
        if serializer.is_valid():
            cluster_info = serializer.validated_data
            logger = LoggerSingleton.get_logger()
            logger.info(f"Cluster info: {cluster_info}")

            BACKEND_URL = os.environ.get("BACKEND_URL", "https://api.adviser.sh")

            # Create cluster record in the backend
            cluster_id_url = f"{BACKEND_URL}/api/v1/clusters"
            response = requests.post(cluster_id_url, headers={"Authorization": f"Bearer {request.auth}"}, json={
              "cloud": cluster_info['cloud'],
              "instanceType": cluster_info['instance_type'],
              "region": cluster_info['region'],
              "setup": cluster_info['setup'],
              "workDir": cluster_info['work_dir']
            })
            cluster = response.json()['cluster']
            logger.info(f"Cluster to be created: {cluster}")
            cluster_id = cluster['id']
            cluster_name = cluster['name']

            # Save the uploaded zip file
            zip_file = request.FILES['zip_file']
            zip_file_path = f"{WORK_DIR_UPLOADS_DIR}/{cluster_name}_workdir_{zip_file.name}"
            default_storage.save(zip_file_path, ContentFile(zip_file.read()))

            # Unzip the file and rename the unzipped folder to {cluster_name}_workdir
            unzip_and_rename(zip_file_path, cluster_name)

            # Get the path to the unzipped folder
            unzipped_folder_path = f"{WORK_DIR_UPLOADS_DIR}/{cluster_name}_workdir"
            cluster_info['work_dir'] = unzipped_folder_path

            # Get aws credentials from the backend
            aws_credentials_url = f"{BACKEND_URL}/api/v1/access-key"
            response = requests.get(aws_credentials_url, headers={"Authorization": f"Bearer {request.auth}"})
            aws_credentials = response.json()
            logger.info(f"AWS credentials: {aws_credentials}")

            env_vars = {"AWS_ACCESS_KEY_ID": aws_credentials['accessKeyId'],
                        "AWS_SECRET_ACCESS_KEY": aws_credentials['secretAccessKey'],
                        "AWS_SESSION_TOKEN": aws_credentials['sessionToken']
                        }

            def on_process_complete():
                # This function will be called after the process completes
                logger.info(f"Cluster creation process completed for {cluster_name}")

                # Update the cluster status to 'READY' via PATCH request
                cluster_status_url = f"{BACKEND_URL}/api/v1/clusters/{cluster_id}/status"
                response = requests.patch(
                    cluster_status_url,
                    json={"status": "READY"},
                    headers={
                        "Authorization": f"Bearer {request.auth}"
                    }
                )
                logger.info(f"Cluster status updated to READY for {cluster_id}")
                if response.status_code != 200:
                    logger.error(f"Failed to update cluster status to READY for {cluster_id}")
            def log_stream():
                process = subprocess.Popen(
                    ["python3", "-u", "api/utils/cluster_create_worker.py",
                    cluster_info["setup"], cluster_info["work_dir"],
                    cluster_info["cloud"], cluster_info["instance_type"],
                    cluster_info["region"], cluster_name],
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
        else:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
