import os
import zipfile
import shutil
from ..utils.constants import WORK_DIR_UPLOADS_DIR

def unzip_and_rename(zip_file_path: str, cluster_name: str) -> str:
    """
    Unzips the contents of a ZIP file into a directory named {cluster_name}_workdir.
    
    Args:
        zip_file_path (str): Path to the ZIP file
        cluster_name (str): Name used for the final directory

    Returns:
        str: Path to the unzipped directory
    """
    target_dir = os.path.join(WORK_DIR_UPLOADS_DIR, f"{cluster_name}_workdir")

    # Clean up existing target directory if it exists
    if os.path.exists(target_dir):
        shutil.rmtree(target_dir)

    os.makedirs(target_dir, exist_ok=True)

    with zipfile.ZipFile(zip_file_path, 'r') as zip_ref:
        zip_ref.extractall(target_dir)

    return target_dir
