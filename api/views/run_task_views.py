# myapp/views.py
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from ..utils.pool_runner import run_with_env_to_file
from .. import process_pool
import uuid

class RunTaskView(APIView):
    def post(self, request):
        name = request.data.get("name")
        if not name:
            return Response({"error": "Missing 'name'"}, status=status.HTTP_400_BAD_REQUEST)

        output_file = f"./task_{uuid.uuid4().hex}.log"
        env_vars = {"NAME": name}

        # Submit to the global pool
        future = process_pool.executor.submit(run_with_env_to_file, env_vars, output_file)
        future.result()
        return Response({
            "message": f"Task started",
            "log_file": output_file
        }, status=status.HTTP_202_ACCEPTED)
