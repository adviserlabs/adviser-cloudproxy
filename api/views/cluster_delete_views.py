from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from ..serializers import ClusterDeleteSerializer
from ..utils.logger import LoggerSingleton
from ..utils.pool_runner import run_with_env_cluster_delete
from private_skypilot.sky import down
from .. import process_pool
import os

class ClusterDeleteView(APIView):
    def delete(self, request):
        serializer = ClusterDeleteSerializer(data=request.data)
        if serializer.is_valid():
            cluster_info = serializer.validated_data
            # Optionally, you can log the environment variables for debugging (be cautious with sensitive data)
            logger = LoggerSingleton.get_logger()
            env_vars = {"AWS_ACCESS_KEY_ID": cluster_info["aws_credentials"]["aws_access_key_id"], 
                        "AWS_SECRET_ACCESS_KEY": cluster_info["aws_credentials"]["aws_secret_access_key"],
                        "AWS_SESSION_TOKEN": cluster_info["aws_credentials"]["aws_session_token"]
                        }
            output_file = f"cluster_delete.log"
            future = process_pool.executor.submit(run_with_env_cluster_delete, env_vars, output_file, cluster_info["cluster_name"])
            future.result()
            return Response({
                "message": f"Task started",
                "log_file": output_file,
            }, status=status.HTTP_200_OK)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)