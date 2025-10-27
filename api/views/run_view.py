import os
import threading

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.http import StreamingHttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView, Response

from api.models import Cluster, Job, Store
from api.serializers.adviser_run_serializers import AdviserRunSerializer
<<<<<<< HEAD
=======
from api.services import aws_service, cluster_service
>>>>>>> main
from api.services.cluster_service import get_envs
from api.utils import get_org_from_request, get_user_from_request
from api.utils.constants import WORK_DIR_UPLOADS_DIR
from api.utils.file_utils import copy_adviser_runner_binary, unzip_and_rename, wrap_command_with_adviser_runner
from api.utils.logger import StructuredLogger, get_structured_logger, inspect_adviser_runner_messages
from api.utils.name_generator import generate_name
from api.utils.setup import get_container_setup, get_store_setup, join_commands
from api.utils.skypilot_io import SkyPilotIO, streaming_content
from api.utils.status_constants import ClusterStatus, JobStatus
from api.utils.store_utils import add_store_with_retries
from private_skypilot import sky


class RunView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logger = get_structured_logger()
        logger.context(method=request.method, path=request.path)

        serializer = AdviserRunSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            org = get_org_from_request(logger, request)
            logger.context(org_id=org.id)

            user = get_user_from_request(logger, request)
            logger.context(user_id=user.id)

            cluster_id = serializer.validated_data.get("cluster_id")
            container = serializer.validated_data.get("container")
            registry_username = serializer.validated_data.get("registry_username")
            registry_password = serializer.validated_data.get("registry_password")
            run = serializer.validated_data.get("run")

            required = Cluster(
                stores=serializer.validated_data.get("stores"),
                num_nodes=serializer.validated_data.get("num_nodes"),
                cloud=serializer.validated_data.get("cloud"),
                instance_type=serializer.validated_data.get("instance_type"),
                region=serializer.validated_data.get("region"),
                nodeos_image_id=serializer.validated_data.get("nodeos_image_id"),
                container_image_uri=serializer.validated_data.get("container_image_uri"),
            )

            is_temporary = False
            setup = None

            if cluster_id:
                # Verify that the cluster exists
                try:
                    cluster = Cluster.objects.get(org_id=org.id, id=cluster_id)
                    if cluster.status != ClusterStatus.READY:
                        return Response({'error': f"Cluster {cluster_id} is not READY"}, status=status.HTTP_400_BAD_REQUEST)
                except Cluster.DoesNotExist:
                    return Response({'error': f"Cluster {cluster_id} not found"}, status=status.HTTP_404_NOT_FOUND)

                # Verify that the cluster is a superset of the requirements
                ok, message = cluster.issuperset(required)
                if not ok:
                    return Response({'error': message}, status=status.HTTP_400_BAD_REQUEST)
            else:
                cluster = None

                # Try to find a READY cluster with matching requirements
                for ready_cluster in Cluster.objects.filter(org_id=org.id, status=ClusterStatus.READY):
                    ok, message = ready_cluster.issuperset(required)
                    if ok:
                        cluster = ready_cluster
                        logger.info(f"Found Adviser cluster {cluster.name} with matching requirements")
                        break

                if not cluster:
                    logger.info("No READY Adviser clusters found with matching requirements, creating temporary cluster")
                    is_temporary = True

                    cluster = Cluster.objects.create(
                        org_id=org.id,
                        user_id=user.id,
                        status=ClusterStatus.PENDING,
                        created_at=timezone.now(),
                        stores=required.stores,
                        num_nodes=required.num_nodes,
                        cloud=required.cloud,
                        instance_type=required.instance_type,
                        region=required.region,
                        nodeos_image_id=required.nodeos_image_id,
                        container_image_uri=required.container_image_uri,
                    )

                    cluster.name = f'adviser-org-{org.id}-clst-{cluster.id}'
                    cluster.short_name = generate_name(cluster.id)
                    cluster.save()

                    setup_list = []

                    if container:
                        setup_list.append(get_container_setup(cluster.container_image_uri, registry_username, registry_password))

                    if cluster.stores:
                        for store in cluster.stores.split(","):
                            logger.debug(f"Adding store {store} to setup")
                            setup_list.append(get_store_setup(store, org.id))

                    for store in Store.objects.filter(org_id=org.id, is_global=True):
                        logger.debug(f"Adding global store {store.name} to setup")
                        setup_list.append(get_store_setup(store.name, org.id))

                    setup = join_commands(setup_list)

            envs: dict[str, str] = get_envs(logger, org, cluster.cloud, cluster.container_image_uri, registry_username, registry_password)

            zip_file = request.FILES['zip_file']
            zip_file_path = f"{WORK_DIR_UPLOADS_DIR}/{cluster.name}_workdir_{zip_file.name}"
            default_storage.save(zip_file_path, ContentFile(zip_file.read()))
            unzip_and_rename(zip_file_path, cluster.name)
            workdir = f"{WORK_DIR_UPLOADS_DIR}/{cluster.name}_workdir"

            if not copy_adviser_runner_binary(workdir):
                return Response({"error": "Failed to copy adviser_runner binary"}, status=status.HTTP_400_BAD_REQUEST)

            job = Job.objects.create(
                user=user,
                status=JobStatus.STARTED,
                work_dir=workdir,
                run=run,
                cloud=cluster.cloud,
                created_at=timezone.now(),
                cluster_id=cluster.id,
            )
            logger.context(job_id=job.id)

            output = "adviser_output"
            if os.path.exists(f"{workdir}/{output}"):
                return Response({"error": f"Output directory {output} already exists in workdir"}, status=status.HTTP_400_BAD_REQUEST)

            adviser_output_mount = "/mnt/adviser_output"
            run = join_commands([f"sudo mkdir -p {adviser_output_mount}/{job.id} && rm -f {output} && ln -s {adviser_output_mount}/{job.id} {output}", run])

            run = wrap_command_with_adviser_runner(run)
            if container:
                run = wrap_run_with_container(logger, workdir, cluster.container_image_uri, run)

            task = sky.Task(setup=setup, run=run, envs=envs, workdir=workdir, num_nodes=cluster.num_nodes)
            if is_temporary:
                task = task.set_storage_mounts({adviser_output_mount: sky.Storage(name=cluster.name)})
                task = task.set_resources(sky.Resources(
                    cloud=sky.Azure() if cluster.cloud == 'azure' else sky.AWS(),
                    instance_type=cluster.instance_type,
                    region=cluster.region,
                    image_id=cluster.nodeos_image_id,
                ))

            output_stream = SkyPilotIO()
            if is_temporary:
                _ = output_stream.write("⚙︎ Creating temporary cluster\n")
            else:
                _ = output_stream.write(f"⚙︎ Running on cluster: {cluster.name}\n")

            if is_temporary:
                logger.debug("sky launch", setup=setup, run=run, envs=envs.keys(), workdir=workdir, num_nodes=cluster.num_nodes, cloud=cluster.cloud, instance_type=cluster.instance_type, region=cluster.region, image_id=cluster.nodeos_image_id, cluster_name=cluster.name, down=is_temporary)
            else:
                logger.debug("sky exec", run=run, envs=envs.keys(), workdir=workdir, cluster_name=cluster.name)

            def stream():
                try:
                    # AWS or Azure credentials must be set for the thread and the task
                    os.environ.update(**envs)

                    if is_temporary:
                        add_store_with_retries(task.storage_mounts[adviser_output_mount], sky.StoreType.AZURE if cluster.cloud == 'azure' else sky.StoreType.S3, cluster.region)
                        job_id, handle = sky.stream_and_get(sky.launch(task, cluster.name, down=True), output_stream=output_stream)
                        if not (job_id and handle):
                            raise Exception("Failed to launch")
                    else:
                        job_id, handle = sky.stream_and_get(sky.exec(task, cluster.name), output_stream=output_stream)
                        if not (job_id and handle):
                            raise Exception("Failed to execute")

                    _ = sky.tail_logs(handle.get_cluster_name(), job_id, True, output_stream=output_stream)

                    is_done = False

                    while not is_done:
                        sky_status = sky.get(sky.job_status(handle.get_cluster_name(), [job_id]))[job_id]

                        if sky_status == sky.JobStatus.RUNNING:
                            job.status = JobStatus.RUNNING
                            job.save()
                            cluster_service.update_cluster_status(logger, cluster.id, ClusterStatus.INUSE)
                        elif sky_status == sky.JobStatus.SUCCEEDED:
                            job.status = JobStatus.SUCCESS
                        elif sky_status in [sky.JobStatus.FAILED_SETUP, sky.JobStatus.FAILED]:
                            job.status = JobStatus.FAIL
                        elif sky_status == sky.JobStatus.CANCELLED:
                            job.status = JobStatus.KILLED

                        symbol = "⚙︎"
                        if job.status in [JobStatus.SUCCESS, JobStatus.FAIL, JobStatus.KILLED]:
                            is_done = True
                            symbol = "✓" if job.status == JobStatus.SUCCESS else "!"
                            job.completed_at = timezone.now()
                            job.save()
                            final_status = ClusterStatus.DELETED if is_temporary else ClusterStatus.READY
                            cluster_service.update_cluster_status(logger, cluster.id, final_status)

                        _ = output_stream.write(f"{symbol} Adviser cluster: {final_status if is_done else cluster.status}, Adviser job: {job.status}\n")
                except Exception as e:
                    _ = output_stream.write(f"Error while streaming output: {e}")
                finally:
                    output_stream.close()

            threading.Thread(target=stream).start()

            # Create inspection callback to parse AdviserRunner status messages
            def inspect_callback(line):
                inspect_adviser_runner_messages(line, str(job.id))

            response = StreamingHttpResponse(streaming_content(output_stream, inspect_callback), content_type='text/plain')
            # Prevent proxy/nginx buffering and timeouts
            response['Cache-Control'] = 'no-cache, no-transform'
            response['X-Accel-Buffering'] = 'no'
            return response
        except Exception as e:
            logger.error(f"Internal Server Error: {e}")
            return Response(status=status.HTTP_500_INTERNAL_SERVER_ERROR)

def wrap_run_with_container(logger: StructuredLogger, workdir: str, container_image_uri: str, run: str) -> str:
    if not container_image_uri:
        container_image_uri = "docker.io/ubuntu:22.04"

    container_workdir = workdir if workdir.startswith("/") else f"/{workdir}"
    containerized_run = f"docker run --rm -v $(pwd):{container_workdir} -w {container_workdir} {container_image_uri} /bin/bash -c \"{run}\""
    logger.info("Container mode enabled", container_image_uri=container_image_uri, original_run=run, container_workdir=container_workdir, containerized_run=containerized_run)

    return containerized_run
