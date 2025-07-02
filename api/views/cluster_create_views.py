from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from django.http import StreamingHttpResponse
from django.conf import settings
from ..serializers import ClusterCreateSerializer
from ..utils.logger import LoggerSingleton, filter_subprocess_output_regex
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
from ..services import aws_service, azure_service, cluster_service
from ..utils import get_user_id_from_request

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
                    "zip_file": "binary file content",
                    "instance_count": 2,
                    "storage_size_gib": 512,
                    "image_id": "ami-0abcdef1234567890"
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

            # Get AWS credentials from local service
            try:
                user_id = get_user_id_from_request(request)

                # DEBUG: Log the authenticated user details
                if settings.DEBUG:
                    logger.debug(f"CLUSTER_CREATE - Authenticated user_id: {user_id}")
                    logger.debug(f"CLUSTER_CREATE - JWT token 'sub': {getattr(request.auth, 'payload', {}).get('sub', 'N/A')}")
                    logger.debug(f"CLUSTER_CREATE - About to lookup credentials for user: {user_id}")

                aws_credentials = aws_service.get_aws_credentials(user_id)
                logger.info(f"AWS credentials: {aws_credentials}")
            except Exception as e:
                logger.error(f"Failed to get AWS credentials: {str(e)}")
                return Response({"error": "Failed to get AWS credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            # Get Azure credentials from local service
            try:
                azure_credentials = azure_service.get_azure_credentials(user_id)

                # DEBUG: Log the organization and subscription details
                if settings.DEBUG:
                    logger.debug(f"CLUSTER_CREATE - Retrieved Azure credentials for user {user_id}")
                    logger.debug(f"CLUSTER_CREATE - Azure subscription ID: {azure_credentials.get('azureSubscriptionId', 'N/A')}")
                    logger.debug(f"CLUSTER_CREATE - Azure client ID: {azure_credentials.get('azureClientId', 'N/A')}")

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
                        }

            # Create cluster record in the local database
            # Get instance_count or use default value of 1
            instance_count = cluster_info.get('instance_count', 1)

            try:
                cluster = cluster_service.create_cluster(
                    user_id=user_id,
                    cloud=cluster_info['cloud'],
                    instance_type=cluster_info['instance_type'],
                    region=cluster_info['region'],
                    setup=cluster_info['setup'],
                    work_dir=cluster_info['work_dir'],
                    instance_count=instance_count,
                    image_id=cluster_info.get('image_id', None)
                )
                logger.info(f"Cluster to be created: {cluster}")
                cluster_id = cluster['id']
                cluster_name = cluster['name']
            except Exception as e:
                logger.error(f"Failed to create cluster: {str(e)}")
                return Response({"error": "Failed to create cluster"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            # Save the uploaded zip file
            zip_file = request.FILES['zip_file']
            zip_file_path = f"{WORK_DIR_UPLOADS_DIR}/{cluster_name}_workdir_{zip_file.name}"
            default_storage.save(zip_file_path, ContentFile(zip_file.read()))

            # Unzip the file and rename the unzipped folder to {cluster_name}_workdir
            unzip_and_rename(zip_file_path, cluster_name)

            # Get the path to the unzipped folder
            unzipped_folder_path = f"{WORK_DIR_UPLOADS_DIR}/{cluster_name}_workdir"
            cluster_info['work_dir'] = unzipped_folder_path

            def on_process_complete(exit_code):
                # This function will be called after the process completes
                logger.info(f"Cluster creation process completed for {cluster_name}")

                if exit_code != 0:
                    new_status = "DELETED"
                else:
                    new_status = "READY"

                # Update the cluster status in the local database
                try:
                    cluster_service.update_cluster_status(cluster_id, new_status)
                    logger.info(f"Cluster status updated to {new_status} for {cluster_id}")
                except Exception as e:
                    logger.error(f"Failed to update cluster status to {new_status} for {cluster_id}: {str(e)}")
            def log_stream():
                # Get instance_count or use default value of 1
                instance_count = cluster_info.get('instance_count', 1)
                # Get optional parameters
                storage_size_gib = cluster_info.get('storage_size_gib', None)
                image_id = cluster_info.get('image_id', None)

                # Build command with optional parameters
                cmd = ["python3", "-u", "api/utils/cluster_create_worker.py",
                      cluster_info["setup"], cluster_info["work_dir"],
                      cluster_info["cloud"], cluster_info["instance_type"],
                      cluster_info["region"], cluster_name, str(instance_count)]

                # Add storage_size_gib if provided
                if storage_size_gib is not None:
                    cmd.append(str(storage_size_gib))
                else:
                    cmd.append("")  # Placeholder for storage_size_gib

                # Add image_id if provided
                if image_id is not None:
                    cmd.append(str(image_id))

                process = subprocess.Popen(
                    cmd,
                    env={**os.environ, **env_vars},
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1
                )

                # Start a thread to monitor process completion
                def monitor_process():
                    exit_code = process.wait()
                    on_process_complete(exit_code)

                Thread(target=monitor_process, daemon=True).start()

                for line in process.stdout:
                    filtered_line = filter_subprocess_output_regex(line)
                    if filtered_line.strip():
                        yield f"{filtered_line.strip()}\n"

            return StreamingHttpResponse(log_stream(), content_type='text/plain')
        else:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
