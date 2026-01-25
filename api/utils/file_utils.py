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


def copy_adviser_runner_binaries(workdir_path: str) -> bool:
    """
    Copy both adviser_runner binaries (AMD64 and ARM64) to the workdir.

    Args:
        workdir_path (str): Path to the unzipped workdir

    Returns:
        bool: True if binaries were successfully copied, False otherwise
    """
    from django.conf import settings
    from api.utils.logger import get_structured_logger

    logger = get_structured_logger()

    for arch in ['amd64', 'arm64']:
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
        target_path = os.path.join(workdir_path, f'adviser_runner_{arch}')
        logger.info("Copying binary to target", target_path=target_path, operation="copy_adviser_runner_binary")

        try:
            shutil.copy2(binary_path, target_path)
            # Make sure it's executable
            os.chmod(target_path, 0o755)
            logger.info("Successfully copied and set executable permissions", target_path=target_path, operation="copy_adviser_runner_binary")
        except Exception as e:
            logger.error("Failed to copy adviser_runner binary",
                        binary_path=binary_path,
                        target_path=target_path,
                        error=str(e),
                        operation="copy_adviser_runner_binary")
            return False

    return True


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
    return f"if [[ \"$(uname -m)\" =~ ^arm|^aarch64 ]]; then ./adviser_runner_arm64 '{quotes_escaped_command}'; else ./adviser_runner_amd64 '{quotes_escaped_command}'; fi"
