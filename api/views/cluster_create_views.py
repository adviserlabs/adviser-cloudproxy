import json
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from django.http import StreamingHttpResponse
from django.conf import settings
from ..serializers import ClusterCreateSerializer
from ..utils.logger import get_structured_logger, filter_subprocess_output_regex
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

    def _InjectSecrets(self, workdir, user_id, logger):
        from ..models import User
        user = User.objects.select_related('org').get(id=user_id)
        org_id = user.org.id
        org_name = user.org.name

        logger.debug("Injecting secrets into workdir... ",
                    user_id=user_id,
                    org_id=org_id,
                    org_name=org_name,
                    endpoint="/api/v1/adviser/run",
                    method="POST")
        
        if org_id == 46 or org_id == 26: # prod and stag IDs for CTC orgs, respectively
            logger.debug("Org matches CTC identifier, injecting CTC secrets")

            import boto3
            from botocore.exceptions import ClientError

            def get_secret(key):

                secret_name = "ctc-azure-ra"
                region_name = "us-east-2"

                # Create a Secrets Manager client
                session = boto3.session.Session()
                client = session.client(
                    service_name='secretsmanager',
                    region_name=region_name
                )

                try:
                    get_secret_value_response = client.get_secret_value(
                        SecretId=secret_name
                    )
                except ClientError as e:
                    # For a list of exceptions thrown, see
                    # https://docs.aws.amazon.com/secretsmanager/latest/apireference/API_GetSecretValue.html
                    raise e

                secret = json.loads(get_secret_value_response['SecretString']).get(key)

                return secret
            
            client_id = get_secret('ctc-azure-ra-application-client-id')
            tenant_id = get_secret('ctc-azure-ra-tenant-id')
            secret = get_secret('ctc-azure-ra-secret')

            logger.debug("Secrets obtained from AWS Secrets Manager")

            os.makedirs(workdir + '/.secrets', exist_ok=True) 
            with open(workdir + '/.secrets/ctc-azure-ra.txt', 'w') as f:
                f.write(client_id + '\n')
                f.write(tenant_id + '\n')
                f.write(secret)
                logger.debug("Successfully wrote secrets to file")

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
                    "image_id": "ami-0abcdef1234567890",
                    "short_name": "my-cluster"
                }
            )
        ]
    )
    def post(self, request):
        serializer = ClusterCreateSerializer(data=request.data)
        if serializer.is_valid():
            cluster_info = serializer.validated_data
            logger = get_structured_logger()
            user_id = get_user_id_from_request(request)
            logger.info("Cluster info received", cluster_info=cluster_info, user_id=user_id, endpoint="/api/v1/clusters/create", method="POST")

            # Get AWS credentials from local service
            try:

                # DEBUG: Log the authenticated user details
                if settings.DEBUG:
                    logger.debug("CLUSTER_CREATE - Authenticated user details", user_id=user_id, jwt_sub=getattr(request.auth, 'payload', {}).get('sub', 'N/A'), endpoint="/api/v1/clusters/create", method="POST")
                    logger.debug("CLUSTER_CREATE - About to lookup credentials", user_id=user_id, endpoint="/api/v1/clusters/create", method="POST")

                aws_credentials = aws_service.get_aws_credentials(user_id)
                logger.info("AWS credentials retrieved", user_id=user_id, endpoint="/api/v1/clusters/create", method="POST")
            except Exception as e:
                logger.error("Failed to get AWS credentials", user_id=user_id, error=str(e), endpoint="/api/v1/clusters/create", method="POST")
                return Response({"error": "Failed to get AWS credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            # Get Azure credentials from local service
            try:
                azure_credentials = azure_service.get_azure_credentials(user_id)

                # DEBUG: Log the organization and subscription details
                logger.debug("CLUSTER_CREATE - Retrieved Azure credentials",
                           user_id=user_id,
                           azure_subscription_id=azure_credentials.get('azureSubscriptionId', 'N/A'),
                           azure_client_id=azure_credentials.get('azureClientId', 'N/A'),
                           operation="azure_credentials_retrieved",
                           endpoint="/api/v1/clusters/create",
                           method="POST")

            except Exception as e:
                logger.error("Failed to get Azure credentials", user_id=user_id, error=str(e), endpoint="/api/v1/clusters/create", method="POST")
                return Response({"error": "Failed to get Azure credentials"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

            env_vars = {"AWS_ACCESS_KEY_ID": aws_credentials['accessKeyId'],
                        "AWS_SECRET_ACCESS_KEY": aws_credentials['secretAccessKey'],
                        "AWS_SESSION_TOKEN": aws_credentials['sessionToken'],
                        "AZURE_TENANT_ID": azure_credentials['azureTenantId'],
                        "AZURE_CLIENT_ID": azure_credentials['azureClientId'],
                        "AZURE_CLIENT_SECRET": azure_credentials['azureClientSecret'],
                        "AZURE_SUBSCRIPTION_ID": azure_credentials['azureSubscriptionId'],
                        }

            # DEBUG: Log the environment variables being set
            logger.debug("CLUSTER_CREATE - Environment variables being set",
                        user_id=user_id,
                        subprocess_azure_subscription_id_from_db=env_vars['AZURE_SUBSCRIPTION_ID'],
                        parent_process_azure_cust_sub_env=os.environ.get('AZURE_CUST_SUB', 'NOT_SET'),
                        parent_process_azure_subscription_id_env=os.environ.get('AZURE_SUBSCRIPTION_ID', 'NOT_SET'),
                        operation="env_vars_setup",
                        endpoint="/api/v1/clusters/create",
                        method="POST")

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
                    image_id=cluster_info.get('image_id', None),
                    short_name=cluster_info.get('short_name', None)
                )
                logger.info("Cluster to be created", cluster=cluster, user_id=user_id, endpoint="/api/v1/clusters/create", method="POST")
                cluster_id = cluster['id']
                cluster_name = cluster['name']
            except Exception as e:
                logger.error("Failed to create cluster", user_id=user_id, error=str(e), endpoint="/api/v1/clusters/create", method="POST")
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

            # Inject any secrets into the workdir for syncing to the cluster
            self._InjectSecrets(unzipped_folder_path, user_id, logger)

            def on_process_complete(exit_code):
                # This function will be called after the process completes
                logger.info("Cluster creation process completed", cluster_name=cluster_name, cluster_id=cluster_id, user_id=user_id, endpoint="/api/v1/clusters/create", method="POST")

                if exit_code != 0:
                    new_status = "DELETED"
                else:
                    new_status = "READY"

                # Update the cluster status in the local database
                try:
                    cluster_service.update_cluster_status(cluster_id, new_status)
                    logger.info("Cluster status updated", cluster_id=cluster_id, new_status=new_status, user_id=user_id, endpoint="/api/v1/clusters/create", method="POST")
                except Exception as e:
                    logger.error("Failed to update cluster status", cluster_id=cluster_id, new_status=new_status, user_id=user_id, error=str(e), endpoint="/api/v1/clusters/create", method="POST")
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

                # DEBUG: Log final subprocess environment
                final_env = {**os.environ, **env_vars}
                logger.debug("CLUSTER_CREATE - Final subprocess environment",
                            user_id=user_id,
                            final_azure_subscription_id=final_env.get('AZURE_SUBSCRIPTION_ID'),
                            final_azure_cust_sub=final_env.get('AZURE_CUST_SUB'),
                            cluster_name=cluster_name,
                            operation="subprocess_final_env",
                            endpoint="/api/v1/clusters/create",
                            method="POST")

                process = subprocess.Popen(
                    cmd,
                    env=final_env,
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
