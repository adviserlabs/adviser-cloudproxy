import os
import time
import random
from django.conf import settings
from django.db import connection
from ..utils.logger import get_structured_logger

logger = get_structured_logger()

def retry_with_backoff(max_retries=5, max_backoff=15, base_delay=0.1, retryable_exceptions=(Exception,)):
    """
    A decorator that retries the decorated function with exponential backoff.

    Args:
        max_retries (int): Maximum number of retries before giving up.
        max_backoff (float): Maximum total time in seconds to keep retrying.
        base_delay (float): Initial delay between retries in seconds.
        retryable_exceptions (tuple): Exception types that trigger a retry.

    Returns:
        The decorator function.
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            retries = 0
            total_delay = 0
            start_time = time.time()

            while True:
                try:
                    return func(*args, **kwargs)
                except retryable_exceptions as e:
                    retries += 1
                    elapsed_time = time.time() - start_time

                    # Check if we've hit our limits
                    if retries > max_retries or elapsed_time >= max_backoff:
                        logger.error("Max retries or max backoff time exceeded", operation="database_retry", service="database", max_retries=max_retries, max_backoff=max_backoff, elapsed_time=elapsed_time, error=str(e))
                        raise

                    # Calculate delay with exponential backoff and jitter
                    delay = min(base_delay * (2 ** (retries - 1)), max_backoff - total_delay)
                    # Add jitter (±25%)
                    jitter = random.uniform(0.75, 1.25)
                    delay = delay * jitter

                    # Ensure we don't exceed max_backoff
                    if total_delay + delay > max_backoff:
                        delay = max(0, max_backoff - total_delay)

                    total_delay += delay

                    logger.warning("Database operation failed, retrying", operation="database_retry", service="database", error=str(e), retry_attempt=retries, max_retries=max_retries, delay=delay, total_delay=total_delay)
                    time.sleep(delay)
        return wrapper
    return decorator

# DatabaseConnection class removed - all database operations now use Django ORM directly
