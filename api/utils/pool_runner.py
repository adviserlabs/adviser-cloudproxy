# myapp/pool_runner.py
import subprocess
import os
from api.utils.logger import get_structured_logger

def run_with_env_to_file_cluster_create(env_vars, output_file, cluster_info):
    logger = get_structured_logger()
    logger.info("Running cluster creation with environment variables", operation="cluster_create", service="cluster", output_file=output_file, cluster_name=cluster_info.get("cluster_name"), cloud=cluster_info.get("cloud"), instance_type=cluster_info.get("instance_type"), region=cluster_info.get("region"))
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
    logger = get_structured_logger()
    logger.info("Running cluster deletion with environment variables", operation="cluster_delete", service="cluster", output_file=output_file, cluster_name=cluster_name)
    with open(output_file, "w") as f:
        subprocess.run(
            ["python3", "api/utils/cluster_delete_worker.py", cluster_name],
            env={**os.environ, **env_vars},
            stdout=f,
            stderr=subprocess.STDOUT
        )