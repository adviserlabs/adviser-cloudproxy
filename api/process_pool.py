from concurrent.futures import ProcessPoolExecutor
import os

# Global process pool
executor = ProcessPoolExecutor(max_workers=int(os.environ.get("MAX_WORKER_PROCESSES", 4)))
