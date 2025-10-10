import os
import re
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
from api.services import aws_service
from api.services.cluster_service import get_envs, get_registry_server
from api.utils import get_org_from_request, get_user_from_request
from api.utils.constants import WORK_DIR_UPLOADS_DIR
from api.utils.file_utils import copy_adviser_runner_binary, unzip_and_rename, wrap_command_with_adviser_runner
from api.utils.logger import StructuredLogger, get_structured_logger
from api.utils.name_generator import generate_name
from api.utils.secret_utils import aws_secret_access_key_key, azure_client_secret_key, get_secret
from api.utils.skypilot_io import SkyPilotIO, streaming_content
from api.utils.status_constants import ClusterStatus, JobStatus
from api.utils.store_utils import add_store_with_retries
from private_skypilot import sky
from private_skypilot.sky.data.mounting_utils import get_az_mount_install_cmd, get_az_mount_cmd, get_mounting_command, get_s3_mount_cmd, get_s3_mount_install_cmd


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
            mount = serializer.validated_data.get("mount")
            container = serializer.validated_data.get("container")
            container_image_uri = serializer.validated_data.get("container_image_uri")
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
            )

            is_temporary = False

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
                for cluster in Cluster.objects.filter(org_id=org.id, status=ClusterStatus.READY):
                    ok, message = cluster.issuperset(required)
                    if ok:
                        logger.info(f"Found Adviser cluster {cluster.name} with matching requirements")
                        break

                if not cluster:
                    logger.info("No READY Adviser clusters found with matching requirements, creating temporary cluster")
                    is_temporary = True

                    cluster = Cluster.objects.create(
                        org_id=org.id,
                        user_id=user.id,
                        status=ClusterStatus.PENDING,
                        setup=serializer.validated_data.get("setup"),
                        created_at=timezone.now(),
                        stores=required.stores,
                        num_nodes=required.num_nodes,
                        cloud=required.cloud,
                        instance_type=required.instance_type,
                        region=required.region,
                        nodeos_image_id=required.nodeos_image_id,
                    )

                    cluster.name = f'adviser-org-{org.id}-clst-{cluster.id}'
                    cluster.short_name = generate_name(cluster.id)
                    cluster.save()

            envs: dict[str, str] = get_envs(logger, org, cluster.cloud, container_image_uri, registry_username, registry_password)

            zip_file = request.FILES['zip_file']
            zip_file_path = f"{WORK_DIR_UPLOADS_DIR}/{cluster.name}_workdir_{zip_file.name}"
            default_storage.save(zip_file_path, ContentFile(zip_file.read()))
            unzip_and_rename(zip_file_path, cluster.name)
            workdir = f"{WORK_DIR_UPLOADS_DIR}/{cluster.name}_workdir"

            if not copy_adviser_runner_binary(workdir):
                return Response({"error": "Failed to copy adviser_runner binary"}, status=status.HTTP_400_BAD_REQUEST)

            if not mount:
                mount = "adviser_output"
                logger.debug(f"Output mount not provided, defaulting to \"{workdir}/{mount}\"")
            if os.path.exists(f"{workdir}/{mount}"):
                return Response({"error": f"Mount {mount} already exists in workdir {workdir}"}, status=status.HTTP_400_BAD_REQUEST)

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

            if cluster.setup:
                setup_list.append(cluster.setup)

            setup = " && ".join([f"({x})" for x in setup_list])

            run = wrap_command_with_adviser_runner(run)
            if container:
                run = wrap_run_with_container(logger, workdir, container_image_uri, run)

            job = Job.objects.create(
                user=user,
                status=JobStatus.STARTED,
                work_dir=workdir,
                run=run,
                mount=mount,
                cloud=cluster.cloud,
                created_at=timezone.now(),
                cluster_id=cluster.id,
                container_image_uri=container_image_uri
            )
            logger.context(job_id=job.id)

            aws_credentials = aws_service.get_credentials(logger, org)
            job.bucket_name = f"adviser-{aws_credentials['accessKeyId']}-c{cluster.id}-j{job.id}".lower()
            job.save()

            store_type = sky.StoreType.AZURE if cluster.cloud == 'azure' else sky.StoreType.S3
            storage = sky.Storage(name=job.bucket_name, persistent=False)
            storage_mounts = {mount: storage}

            task = sky.Task(setup=setup, run=run, envs=envs, workdir=workdir, num_nodes=cluster.num_nodes, storage_mounts=storage_mounts)
            if is_temporary:
                cloud = sky.Azure() if cluster.cloud == 'azure' else sky.AWS()
                task = task.set_resources(sky.Resources(cloud, cluster.instance_type, region=cluster.region, image_id=cluster.nodeos_image_id))

            output_stream = SkyPilotIO()
            _ = output_stream.write(f"⚙︎ Running on cluster: {cluster.name}\n")

            logger.debug("sky launch", setup=setup, run=run, envs=envs.keys(), workdir=workdir, num_nodes=cluster.num_nodes, storage_mounts=storage_mounts, cloud=cluster.cloud, instance_type=cluster.instance_type, region=cluster.region, image_id=cluster.nodeos_image_id, cluster_name=cluster.name, down=is_temporary)

            def stream():
                os.environ.update(**envs)

                add_store_with_retries(storage, store_type, cluster.region)

                job_id, handle = sky.stream_and_get(sky.launch(task, cluster.name, down=is_temporary), output_stream=output_stream)
                if not (job_id and handle):
                    raise Exception("Failed to launch cluster")

                _ = sky.tail_logs(handle.get_cluster_name(), job_id, True, output_stream=output_stream)

                is_done = False

                while not is_done:
                    sky_status = sky.get(sky.job_status(handle.get_cluster_name(), [job_id]))[job_id]

                    if sky_status == sky.JobStatus.RUNNING:
                        job.status = JobStatus.RUNNING
                        job.save()
                        cluster.status = ClusterStatus.INUSE
                        cluster.save()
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
                        cluster.status = ClusterStatus.DELETED if is_temporary else ClusterStatus.READY
                        cluster.save()

                    _ = output_stream.write(f"{symbol} Adviser cluster: {cluster.status}, Adviser job: {job.status}\n")

                output_stream.close()

            threading.Thread(target=stream).start()

            response = StreamingHttpResponse(streaming_content(output_stream), content_type='text/plain')
            # Prevent proxy/nginx buffering and timeouts
            response['Cache-Control'] = 'no-cache, no-transform'
            response['X-Accel-Buffering'] = 'no'
            return response
        except Exception as e:
            logger.error(f"Internal Server Error: {e}")
            return Response(status=status.HTTP_500_INTERNAL_SERVER_ERROR)

def get_container_setup(container_image_uri: str, registry_username: str, registry_password: str) -> str:
    return f"docker login {get_registry_server(container_image_uri)} --username {registry_username} --password {registry_password}"

def get_store_setup(store: str, org_id: str) -> str:
    """
    Get the setup script for the store, which can be one of the following:
        1. Azure Blob Storage URL
        2. Amazon S3 URI
        3. An Adviser Store, backed by (1) or (2)
    """

    mount_path = None
    install_cmd = None
    mount_cmd = None

    az_re = re.compile(r"https://(.+)\.blob\.core\.windows\.net/(.+)")
    s3_re = re.compile(r"s3://(.+)")

    az_match = az_re.match(store)
    s3_match = s3_re.match(store)

    if az_match:
        mount_path = az_match.group(2)
        mount_cmd = get_az_mount_cmd(az_match.group(2), az_match.group(1), mount_path)
    elif s3_match:
        mount_path = s3_match.group(1)
        mount_cmd = get_s3_mount_cmd(s3_match.group(1), mount_path)
    else:
        store = Store.objects.get(org_id=org_id, name=store)
        mount_path = str(store.name)

        az_match = az_re.match(store.url)
        s3_match = s3_re.match(store.url)

        if az_match:
            azure_client_secret = None
            if store.azure_client_id and store.azure_tenant_id:
                azure_client_secret = get_secret(azure_client_secret_key(str(store.org_id), str(store.name)))
            mount_cmd = get_az_mount_cmd(
                az_match.group(2),
                az_match.group(1),
                mount_path,
                azure_client_id=store.azure_client_id,
                azure_client_secret=azure_client_secret,
                azure_tenant_id=store.azure_tenant_id,
            )
        elif s3_match:
            mount_cmd = get_s3_mount_cmd(bucket_name=s3_match.group(1), mount_path=mount_path)
            aws_secret_access_key = None
            if store.aws_access_key_id:
                aws_secret_access_key = get_secret(aws_secret_access_key_key(str(store.org_id), str(store.name)))
                mount_cmd = f"export AWS_ACCESS_KEY_ID={store.aws_access_key_id}; export AWS_SECRET_ACCESS_KEY={aws_secret_access_key}; {mount_cmd}"
        else:
            raise Exception("invalid store")

    if az_match:
        install_cmd = get_az_mount_install_cmd()
    else:
        install_cmd = get_s3_mount_install_cmd()
        # Mitigate bug where mount is not populated when accessed immediately
        mount_cmd += " && sleep 1"

    return get_mounting_command(mount_path, install_cmd, mount_cmd)

def join_commands(commands: list[str]) -> str:
    return " && ".join([f"({x})" for x in commands])

def wrap_run_with_container(logger: StructuredLogger, workdir: str, container_image_uri: str, run: str) -> str:
    if not container_image_uri:
        container_image_uri = "docker.io/ubuntu:22.04"

    container_workdir = workdir if workdir.startswith("/") else f"/{workdir}"
    containerized_run = f"docker run --rm -v $(pwd):{container_workdir} -w {container_workdir} {container_image_uri} /bin/bash -c \"{run}\""
    logger.info("Container mode enabled", container_image_uri=container_image_uri, original_run=run, container_workdir=container_workdir, containerized_run=containerized_run)

    return containerized_run
