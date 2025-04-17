from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from ..serializers import ClusterCreateSerializer
from ..utils.logger import LoggerSingleton
from ..utils.pool_runner import run_with_env_to_file_cluster_create
from .. import process_pool
import uuid
import os
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile


class ClusterCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ClusterCreateSerializer(data=request.data)
        if serializer.is_valid():
            cluster_info = serializer.validated_data
            logger = LoggerSingleton.get_logger()
            logger.info(f"Cluster info: {cluster_info}")

            # Save the uploaded zip file
            zip_file = request.FILES['zip_file']
            zip_file_path = f"uploads/{uuid.uuid4().hex}_{zip_file.name}"
            default_storage.save(zip_file_path, ContentFile(zip_file.read()))

            output_file = f"./task_{uuid.uuid4().hex}.log"
            env_vars = {"AWS_ACCESS_KEY_ID": cluster_info["aws_credentials"]["aws_access_key_id"], 
                        "AWS_SECRET_ACCESS_KEY": cluster_info["aws_credentials"]["aws_secret_access_key"],
                        "AWS_SESSION_TOKEN": cluster_info["aws_credentials"]["aws_session_token"]
                        }
            # Submit to the global pool
            # future = process_pool.executor.submit(run_with_env_to_file_cluster_create, env_vars, output_file, cluster_info)
            # future.result()
            return Response({
                "message": f"Task started",
                "log_file": output_file,
                "zip_file": zip_file_path
            }, status=status.HTTP_202_ACCEPTED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
