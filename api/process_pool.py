from concurrent.futures import ProcessPoolExecutor

# Global process pool — max 4 concurrent processes
executor = ProcessPoolExecutor(max_workers=4)
