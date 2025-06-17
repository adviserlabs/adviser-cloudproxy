import time
from .logger import LoggerSingleton

def add_store_with_retries(storage, storage_type, region=None):
    logger = LoggerSingleton.get_logger()
    max_retry = 7
    base_wait_time = 2  # Initial wait time in seconds

    # Construct storage before adding store (required in recent SkyPilot versions)
    try:
        storage.construct()
    except Exception as e:
        logger.error(f"Failed to construct storage: {str(e)}")
        raise

    for i in range(max_retry):
        try:
            storage.add_store(storage_type, region=region)  # Transfers data from local to cloud storage
            break  # Exit loop if successful
        except Exception as e:
            wait_time = base_wait_time * (2 ** i)  # Exponential backoff
            logger.debug(f"Attempt {i + 1} failed: {str(e)}. Retrying in {wait_time} seconds...")
            
            if i < max_retry - 1:  # Ensure wait only happens if there are retries left
                time.sleep(wait_time)
            else:
                logger.error("Max retries reached. Exiting.")
                raise e  # Re-raise the last exception
