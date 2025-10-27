import os
import threading

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.http import StreamingHttpResponse
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, OpenApiResponse
from private_skypilot import sky
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api.models import Cluster, Store
from api.serializers.cluster_create_serializers import ClusterCreateSerializer
from api.services import job_service
from api.services.cluster_service import cluster_service, get_envs
from api.utils import get_org_from_request, get_user_from_request
from api.utils.constants import WORK_DIR_UPLOADS_DIR
from api.utils.file_utils import unzip_and_rename
from api.utils.logger import get_structured_logger
from api.utils.name_generator import generate_name
from api.utils.setup import join_commands
from api.utils.skypilot_io import SkyPilotIO, streaming_content
from api.utils.status_constants import ClusterStatus
from api.utils.store_utils import add_store_with_retries
from api.views.run_view import get_container_setup, get_store_setup


class ClusterView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ClusterCreateSerializer,
        responses={
            200: OpenApiResponse(),
            400: OpenApiResponse(),
            500: OpenApiResponse(),
        }
    )
    def post(self, request):
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        try:
            serializer = ClusterCreateSerializer(data=request.data)
            if not serializer.is_valid():
                logger.error(str(serializer.errors))
                return Response(
                    serializer.errors,
                    status=status.HTTP_400_BAD_REQUEST
                )

            org = get_org_from_request(logger, request)
            logger.context(org_id=org.id)

            user = get_user_from_request(logger, request)
            logger.context(user_id=user.id)

            setup = serializer.validated_data.get("setup")
            container = serializer.validated_data.get("container")
            container_image_uri = serializer.validated_data.get("container_image_uri")
            registry_username = serializer.validated_data.get("registry_username")
            registry_password = serializer.validated_data.get("registry_password")
            stores = serializer.validated_data.get("stores")
            num_nodes = serializer.validated_data.get("num_nodes")
            cloud = serializer.validated_data.get("cloud")
            instance_type = serializer.validated_data.get("instance_type")
            region = serializer.validated_data.get("region")
            image_id = serializer.validated_data.get("image_id")

            cluster = Cluster.objects.create(
                org_id=org.id,
                user_id=user.id,
                cloud=cloud,
                status=ClusterStatus.PENDING,
                instance_type=instance_type,
                region=region,
                num_nodes=num_nodes,
                nodeos_image_id=image_id,
                created_at=timezone.now(),
                stores=stores,
                container_image_uri=container_image_uri,
            )

            cluster.name = f'adviser-org-{cluster.org_id}-clst-{cluster.id}'
            cluster.short_name = generate_name(cluster.id)
            cluster.save()

            setup_list = []

            if container:
                setup_list.append(get_container_setup(container_image_uri, registry_username, registry_password))

            if cluster.stores:
                for store in cluster.stores.split(","):
                    logger.debug(f"Adding store {store} to setup")
                    setup_list.append(get_store_setup(store, org.id))

            for store in Store.objects.filter(org_id=org.id, is_global=True):
                logger.debug(f"Adding global store {store.name} to setup")
                setup_list.append(get_store_setup(store.name, org.id))

            if setup:
                setup_list.append(setup)

            setup = join_commands(setup_list)

            envs = get_envs(logger, org, cloud)

            zip_file = request.FILES['zip_file']
            zip_file_path = f"{WORK_DIR_UPLOADS_DIR}/{cluster.name}_workdir_{zip_file.name}"
            default_storage.save(zip_file_path, ContentFile(zip_file.read()))
            unzip_and_rename(zip_file_path, cluster.name)
            workdir = f"{WORK_DIR_UPLOADS_DIR}/{cluster.name}_workdir"

            output = "adviser_output"
            if os.path.exists(f"{workdir}/{output}"):
                return Response({"error": f"Output directory {output} already exists in workdir"}, status=status.HTTP_400_BAD_REQUEST)

            adviser_output_mount = "/mnt/adviser_output"

            cloud = sky.Azure() if cloud == 'azure' else sky.AWS()

            task = sky.Task(
                setup=setup,
                envs=envs,
                workdir=workdir,
                num_nodes=num_nodes,
                storage_mounts={adviser_output_mount: sky.Storage(name=cluster.name)},
                resources=sky.Resources(
                    cloud=cloud,
                    instance_type=instance_type,
                    region=region,
                    image_id=image_id,
                ),
            )

            output_stream = SkyPilotIO()
            _ = output_stream.write(f"⚙︎ Creating cluster: {cluster.name}\n")

            logger.debug("sky launch", setup=setup, envs=envs.keys(), workdir=workdir, num_nodes=num_nodes, cloud=cloud, instance_type=instance_type, region=region, image_id=image_id, cluster_name=cluster.name)

            def stream():
                try:
                    # AWS or Azure credentials must be set for the thread and the task
                    os.environ.update(**envs)

                    add_store_with_retries(task.storage_mounts[adviser_output_mount], sky.StoreType.AZURE if cluster.cloud == 'azure' else sky.StoreType.S3, cluster.region)
                    job_id, handle = sky.stream_and_get(sky.launch(task, cluster.name), output_stream=output_stream)
                    if not (job_id and handle):
                        raise Exception("Failed to launch cluster")

                    _ = sky.tail_logs(handle.get_cluster_name(), job_id, True, output_stream=output_stream)

                    # Wait for a terminal state
                    status = ClusterStatus.PENDING

                    while status == ClusterStatus.PENDING:
                        sky_status = sky.get(sky.job_status(handle.get_cluster_name(), [job_id]))[job_id]

                        symbol = "⚙︎"
                        if sky_status == sky.JobStatus.SUCCEEDED:
                            symbol = "✓"
                            status = ClusterStatus.READY
                        elif sky_status == sky.JobStatus.FAILED_SETUP:
                            symbol = "!"
                            status = ClusterStatus.DELETED
                        elif sky_status in [sky.JobStatus.FAILED, sky.JobStatus.CANCELLED]:
                            symbol = "!"
                            status = ClusterStatus.DELETED

                        _ = output_stream.write(f"{symbol} Adviser cluster status: {status}\n")
                except Exception as e:
                    _ = output_stream.write(f"Error while streaming output: {e}")
                    status = ClusterStatus.DELETED
                finally:
                    output_stream.close()

                cluster_service.update_cluster_status(logger, cluster.id, status)

            threading.Thread(target=stream, daemon=True).start()

            return StreamingHttpResponse(streaming_content(output_stream), content_type='text/plain')
        except Exception as e:
            logger.error("Internal Server Error", error=e)
            return Response(status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="id",
                type=int,
                required=True,
                location=OpenApiParameter.PATH,
            )
        ],
        responses={
            204: OpenApiResponse(),
            404: OpenApiResponse(),
            500: OpenApiResponse(),
        }
    )
    def delete(self, request, id: int):
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        try:
            org = get_org_from_request(logger, request)
            logger.context(org_id=org.id)

            try:
                cluster = Cluster.objects.get(id=id, org_id=org.id)
                logger.debug(f"Found cluster {cluster.id}")
                if cluster.status == ClusterStatus.DELETED:
                    return Response({"error": f"Cluster {cluster.id} is already deleted"}, status=status.HTTP_400_BAD_REQUEST)
            except Cluster.DoesNotExist as e:
                logger.error(f"Cluster {id} not found", error=e)
                return Response(status=status.HTTP_404_NOT_FOUND)

            try:
                with transaction.atomic():
                    # First, update the cluster status to 'DELETED' to prevent race conditions
                    cluster_service.update_cluster_status(logger, id, ClusterStatus.DELETED)
                    logger.debug("Cluster status updated to DELETED")

                    # Then kill all jobs associated with this cluster
                    killed_jobs_count = job_service.kill_jobs_for_cluster(logger, id)
                    logger.debug("Jobs killed for deleted cluster", killed_jobs_count=killed_jobs_count)
            except Exception as e:
                cluster_service.update_cluster_status(logger, id, ClusterStatus.DELETED)
                logger.debug("Fallback: Cluster status updated to DELETED after cleanup error", error=e)
        except Exception as e:
            logger.error("Internal Server Error", error=e)
            return Response(status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # Make a best effort to delete the SkyPilot cluster, but always return 200 no matter the outcome
        try:
            envs = get_envs(logger, org, cluster.cloud)
            os.environ.update(**envs)

            logger.debug("sky down", cluster_name=cluster.name, envs=envs.keys())
            request_id = sky.down(cluster.name)
            logger.debug("sky down", request_id=request_id)
        except Exception as e:
            logger.error("Failed to delete SkyPilot cluster", error=e)

        return Response(status=status.HTTP_204_NO_CONTENT)
