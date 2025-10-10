import re

from api.models import Store
from api.services.cluster_service import get_registry_server
from api.utils.secret_utils import aws_secret_access_key_key, azure_client_secret_key, get_secret
from private_skypilot.sky.data.mounting_utils import get_az_mount_cmd, get_az_mount_install_cmd, get_mounting_command, get_s3_mount_cmd, get_s3_mount_install_cmd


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
