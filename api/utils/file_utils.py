import os
import zipfile
import shutil
import platform
import io
from api.utils.constants import WORKDIR_UPLOADS_DIR

def unzip_and_rename(zip_file_contents: bytes, cluster_name: str) -> str:
    """
    Unzips the contents of a ZIP file into a directory named {cluster_name}_workdir.

    Args:
        zip_file_contents (bytes): In-memory ZIP file contents (bytes)
        cluster_name (str): Name used for the final directory

    Returns:
        str: Path to the unzipped directory
    """
    target_dir = os.path.join(WORKDIR_UPLOADS_DIR, f"{cluster_name}_workdir")

    # Clean up existing target directory if it exists
    if os.path.exists(target_dir):
        shutil.rmtree(target_dir)

    os.makedirs(target_dir, exist_ok=True)

    with zipfile.ZipFile(io.BytesIO(zip_file_contents), 'r') as f:
        f.extractall(target_dir)

    return target_dir


def copy_adviser_runner_binary(workdir_path: str) -> bool:
    """
    Copy the appropriate adviser_runner binary to the workdir based on the server's platform.

    Args:
        workdir_path (str): Path to the unzipped workdir

    Returns:
        bool: True if binary was successfully copied, False otherwise

    Bugs:
        This gets the architecture of the ACP server, not of the cluster where the user's
        job will be running. Need to somehow deduce the architecture of the destination
        cluster and copy the appropriate binary. See TODO below.
    """
    from django.conf import settings
    from api.utils.logger import get_structured_logger

    logger = get_structured_logger()

    # Detect platform architecture
    # TODO: needs to be architecture of destination cluster, not this server we are on
    machine = platform.machine().lower()
    logger.info("Detected platform architecture", machine=machine, operation="copy_adviser_runner_binary")

    # Map platform.machine() output to our binary naming
    if machine in ['x86_64', 'amd64']:
        arch = 'amd64'
    elif machine in ['arm64', 'aarch64']:
        arch = 'arm64'
    else:
        # Unsupported architecture
        logger.error("Unsupported architecture for adviser_runner binary", machine=machine, operation="copy_adviser_runner_binary")
        return False

    arch = "amd64"
    logger.info("Mapped to binary architecture", arch=arch, operation="copy_adviser_runner_binary")

    # Construct path to adviser_runner binary
    # BASE_DIR is /path/to/adviser-cloudproxy, adviser_runner is in the same directory
    project_root = settings.BASE_DIR  # adviser-cloudproxy directory
    binary_path = os.path.join(project_root, 'adviser_runner', 'build', f'adviser_runner-linux-{arch}')

    logger.info("Checking for adviser_runner binary",
                binary_path=binary_path,
                project_root=project_root,
                base_dir=settings.BASE_DIR,
                operation="copy_adviser_runner_binary")

    # Check if binary exists
    if not os.path.exists(binary_path):
        logger.error("adviser_runner binary not found", binary_path=binary_path, operation="copy_adviser_runner_binary")
        return False

    logger.info("Binary found, attempting to copy", binary_path=binary_path, operation="copy_adviser_runner_binary")

    # Copy binary to workdir
    target_path = os.path.join(workdir_path, 'adviser_runner')
    logger.info("Copying binary to target", target_path=target_path, operation="copy_adviser_runner_binary")

    try:
        shutil.copy2(binary_path, target_path)
        # Make sure it's executable
        os.chmod(target_path, 0o755)
        logger.info("Successfully copied and set executable permissions", target_path=target_path, operation="copy_adviser_runner_binary")
        return True
    except Exception as e:
        logger.error("Failed to copy adviser_runner binary",
                     binary_path=binary_path,
                     target_path=target_path,
                     error=str(e),
                     operation="copy_adviser_runner_binary")
        return False


def wrap_command_with_adviser_runner(user_command: str) -> str:
    """
    Wrap a user command with adviser_runner, properly escaping single quotes.

    Args:
        user_command (str): The user's command to wrap

    Returns:
        str: The command wrapped with ./adviser_runner
    """
    # Escape single quotes in the command by replacing ' with '\''
    quotes_escaped_command = user_command.replace("'", "'\\''")

    # Wrap the user's command with adviser_runner
    return f"./adviser_runner '{quotes_escaped_command}'"
