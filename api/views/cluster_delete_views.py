from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.http import StreamingHttpResponse
from ..serializers import ClusterDeleteSerializer
from ..utils.logger import LoggerSingleton
from ..utils.pool_runner import run_with_env_cluster_delete
from .. import process_pool
import os
import subprocess
from threading import Thread
import requests

class ClusterDeleteView(APIView):
    def delete(self, request):
        serializer = ClusterDeleteSerializer(data=request.data)
        if serializer.is_valid():
            cluster_info = serializer.validated_data
            logger = LoggerSingleton.get_logger()
            env_vars = {"AWS_ACCESS_KEY_ID": cluster_info["aws_credentials"]["aws_access_key_id"], 
                        "AWS_SECRET_ACCESS_KEY": cluster_info["aws_credentials"]["aws_secret_access_key"],
                        "AWS_SESSION_TOKEN": cluster_info["aws_credentials"]["aws_session_token"]
                        }
            output_file = f"cluster_delete.log"

            def on_process_complete():
                # This function will be called after the process completes
                logger.info(f"Cluster deletion process completed for {cluster_info['cluster_name']}")
                
                # Update the cluster status to 'DELETED' via PATCH request
                BACKEND_URL = os.environ.get("BACKEND_URL", "https://api.adviser.sh")
                cluster_status_url = f"{BACKEND_URL}/api/v1/clusters/{cluster_info['cluster_id']}/status"
                response = requests.patch(
                    cluster_status_url,
                    json={"status": "DELETED"},
                    headers={
                        "Authorization": f"Bearer {request.auth}"
                    }
                )
                logger.info(f"Cluster status updated to DELETED for {cluster_info['cluster_id']}")
                if response.status_code != 200:
                    logger.error(f"Failed to update cluster status to DELETED for {cluster_info['cluster_id']}")

            def log_stream():
                process = subprocess.Popen(
                    ["python3", "-u", "api/utils/cluster_delete_worker.py",
                    cluster_info["cluster_name"]],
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
