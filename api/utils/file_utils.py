import os
import zipfile
import shutil
from ..utils.constants import WORK_DIR_UPLOADS_DIR

def unzip_and_rename(zip_file_path: str, cluster_name: str) -> str:
    """
    Unzips a file and renames the root directory to {cluster_name}_workdir.
    
    Args:
        zip_file_path (str): Path to the zip file
        cluster_name (str): Name of the cluster to use in the final directory name
        
    Returns:
        str: Path to the final unzipped directory
    """
    with zipfile.ZipFile(zip_file_path, 'r') as zip_ref:
        # Get the list of files in the zip
        file_list = zip_ref.namelist()
        
        # Find the root directory name (if any)
        root_dir = None
        if file_list:
            first_path = file_list[0]
            if '/' in first_path:
                root_dir = first_path.split('/')[0]
            else:
                # If no root directory, create one with cluster name
                root_dir = cluster_name + '_workdir'
                os.makedirs(f"{WORK_DIR_UPLOADS_DIR}/{root_dir}", exist_ok=True)
        
        # Extract all files
        zip_ref.extractall(WORK_DIR_UPLOADS_DIR)
        
        # If there was a root directory, rename it to the cluster name
        if root_dir:
            target_dir = f"{WORK_DIR_UPLOADS_DIR}/{cluster_name}_workdir"
            if os.path.exists(target_dir):
                # Remove existing directory if it exists
                shutil.rmtree(target_dir)
            os.rename(f"{WORK_DIR_UPLOADS_DIR}/{root_dir}", target_dir)
            return target_dir
        
        return f"{WORK_DIR_UPLOADS_DIR}/{root_dir}" 