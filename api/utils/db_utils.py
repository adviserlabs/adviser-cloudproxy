import os
import time
import random
import mysql.connector
from django.conf import settings
from urllib.parse import urlparse
from ..utils.logger import LoggerSingleton

logger = LoggerSingleton.get_logger()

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
                        logger.error(f"Max retries ({max_retries}) or max backoff time ({max_backoff}s) exceeded after {elapsed_time:.2f}s. Error: {str(e)}")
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
                    
                    logger.warning(f"Database operation failed: {str(e)}. Retrying in {delay:.2f}s (retry {retries}/{max_retries}, total delay: {total_delay:.2f}s)")
                    time.sleep(delay)
        return wrapper
    return decorator

class DatabaseConnection:
    """Utility class for database operations"""
    
    @staticmethod
    @retry_with_backoff(
        max_retries=5, 
        max_backoff=15, 
        base_delay=0.1,
        retryable_exceptions=(
            mysql.connector.Error, 
            mysql.connector.InterfaceError,
            mysql.connector.ProgrammingError,
            mysql.connector.OperationalError,
            ConnectionError,
            TimeoutError
        )
    )
    def get_connection():
        """Create a database connection using DATABASE_URL with retry logic"""
        try:
            # Parse DATABASE_URL
            db_url = os.environ.get('DATABASE_URL') or settings.DATABASE_URL
            url = urlparse(db_url)
            
            # Extract connection parameters
            user = url.username
            password = url.password
            host = url.hostname
            port = url.port or 3306
            database = url.path.strip('/')
            
            # Create connection
            connection = mysql.connector.connect(
                user=user,
                password=password,
                host=host,
                port=port,
                database=database
            )
            
            return connection
        except Exception as e:
            logger.error(f"Database connection error: {str(e)}")
            raise
    
    @staticmethod
    @retry_with_backoff(
        max_retries=5, 
        max_backoff=15, 
        base_delay=0.1,
        retryable_exceptions=(
            mysql.connector.Error, 
            mysql.connector.InterfaceError,
            mysql.connector.ProgrammingError,
            mysql.connector.OperationalError,
            ConnectionError,
            TimeoutError
        )
    )
    def execute_query(query, params=None, fetch_one=False, fetch_all=False):
        """Execute a query and optionally fetch results with retry logic"""
        connection = None
        cursor = None
        try:
            connection = DatabaseConnection.get_connection()
            cursor = connection.cursor(dictionary=True)
            cursor.execute(query, params or ())
            
            result = None
            if fetch_one:
                result = cursor.fetchone()
            elif fetch_all:
                result = cursor.fetchall()
            else:
                connection.commit()
                result = {"affected_rows": cursor.rowcount}
                
            return result
        except Exception as e:
            if connection:
                connection.rollback()
            logger.error(f"Database query error: {str(e)}")
            raise
        finally:
            if cursor:
                cursor.close()
            if connection:
                connection.close()