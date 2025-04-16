# myapp/pool_runner.py
import subprocess
import os
from api.utils.logger import LoggerSingleton
def run_with_env_to_file(env_vars, output_file):
    logger = LoggerSingleton.get_logger()
    logger.info(f"Running with env: {env_vars} to file: {output_file}")
    with open(output_file, "w") as f:
        subprocess.run(
            ["python3", "api/utils/cluster_create_worker.py", "a", "b", "c", "d", "e", "f"],
            env={**os.environ, **env_vars},
            stdout=f,
            stderr=subprocess.STDOUT
        )

def run_with_env_to_file_cluster_create(env_vars, output_file, cluster_info):
    logger = LoggerSingleton.get_logger()
    logger.info(f"Running with env: {env_vars} to file: {output_file}")
    with open(output_file, "w") as f:
        subprocess.run(
            ["python3", "api/utils/cluster_create_worker.py", 
            cluster_info["setup"], cluster_info["work_dir"], 
            cluster_info["cloud"], cluster_info["instance_type"],
            cluster_info["region"], cluster_info["cluster_name"]],
            env={**os.environ, **env_vars},
            stdout=f,
            stderr=subprocess.STDOUT
        )

def run_with_env_cluster_delete(env_vars,output_file, cluster_name):
    logger = LoggerSingleton.get_logger()
    logger.info(f"Running with env: {env_vars} to delete cluster: {cluster_name}")
    with open(output_file, "w") as f:
        subprocess.run(
            ["python3", "api/utils/cluster_delete_worker.py", cluster_name],
            env={**os.environ, **env_vars},
            stdout=f,
            stderr=subprocess.STDOUT
        )