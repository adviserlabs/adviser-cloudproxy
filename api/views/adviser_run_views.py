from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from api.serializers import AdviserRunSerializer
from api.utils.logger import LoggerSingleton
import subprocess
import os
from rest_framework import status
from django.http import StreamingHttpResponse

class AdviserRunView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = AdviserRunSerializer(data=request.data)
        if serializer.is_valid():
            job_run_info = serializer.validated_data
            logger = LoggerSingleton.get_logger()
            logger.info(f"Job run info: {job_run_info}")


            env_vars = {"AWS_ACCESS_KEY_ID": job_run_info["aws_credentials"]["aws_access_key_id"], 
                        "AWS_SECRET_ACCESS_KEY": job_run_info["aws_credentials"]["aws_secret_access_key"],
                        "AWS_SESSION_TOKEN": job_run_info["aws_credentials"]["aws_session_token"]
                        }
            if ("work_dir" not in job_run_info):
                job_run_info["work_dir"] = "."
            if ("mount" not in job_run_info):
                job_run_info["mount"] = ""
            if ("bucket_name" not in job_run_info):
                job_run_info["bucket_name"] = ""
            def log_stream():
                process = subprocess.Popen(
                    ["python3", "-u", "api/utils/adviser_run_worker.py",
                    job_run_info["run_command"], job_run_info["work_dir"], 
                    job_run_info["cloud"], job_run_info["instance_type"],
                    job_run_info["region"], job_run_info["cluster_name"],
                    job_run_info["mount"], job_run_info["bucket_name"]],
                    env={**os.environ, **env_vars},
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1
                )
                for line in process.stdout:
                    yield f"{line.strip()}\n\n"
            return StreamingHttpResponse(log_stream(), content_type='text/plain')
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
