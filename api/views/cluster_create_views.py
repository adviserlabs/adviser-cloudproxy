from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from ..serializers import ClusterCreateSerializer
from private_skypilot.sky import Task, AWS, Azure, Resources, launch, down
from ..utils.logger import LoggerSingleton

class ClusterCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ClusterCreateSerializer(data=request.data)
        if serializer.is_valid():
            cluster_info = serializer.validated_data
            logger = LoggerSingleton.get_logger()
            logger.info(f"Cluster info: {cluster_info}")
            return Response({
                "cluster_name": cluster_info["cluster_name"],
                "cloud": cluster_info["cloud"],
                "region": cluster_info["region"],
                "instance_type": cluster_info["instance_type"],
                "work_dir": cluster_info["work_dir"],
                "setup": cluster_info["setup"],
                "aws_credentials": cluster_info["aws_credentials"] if cluster_info["cloud"] == "aws" else None,
            })
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
