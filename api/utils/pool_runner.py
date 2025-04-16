# myapp/pool_runner.py
import subprocess
import os
from api.utils.logger import LoggerSingleton
def run_with_env_to_file(env_vars, output_file):
    logger = LoggerSingleton.get_logger()
    logger.info(f"Running with env: {env_vars} to file: {output_file}")
    with open(output_file, "w") as f:
        subprocess.run(
            ["python3", "api/utils/worker.py"],
            env={**os.environ, **env_vars},
            stdout=f,
            stderr=subprocess.STDOUT
        )
