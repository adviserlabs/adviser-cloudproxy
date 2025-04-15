import subprocess
import os
from concurrent.futures import ProcessPoolExecutor, as_completed

def run_with_env_to_file(args):
    env_vars, output_file = args
    with open(output_file, "w") as f:
        subprocess.run(
            ["python3", "demo_worker.py"],  # Use "python" if "python3" not available
            env={**os.environ, **env_vars},
            stdout=f,
            stderr=subprocess.STDOUT
        )

if __name__ == "__main__":
    jobs = [
        ({"NAME": "TaskA"}, "output_A.log"),
        ({"NAME": "TaskB"}, "output_B.log"),
        ({"NAME": "TaskC"}, "output_C.log"),
        ({"NAME": "TaskD"}, "output_D.log"),
    ]

    max_workers = 2  # Only 2 subprocesses at a time

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(run_with_env_to_file, job) for job in jobs]

        for future in as_completed(futures):
            future.result()  # Raises any exceptions
