import os
import mysql.connector
from django.conf import settings
from urllib.parse import urlparse
from ..utils.logger import LoggerSingleton

logger = LoggerSingleton.get_logger()

class DatabaseConnection:
    """Utility class for database operations"""
    
    @staticmethod
    def get_connection():
        """Create a database connection using DATABASE_URL"""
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
    def execute_query(query, params=None, fetch_one=False, fetch_all=False):
        """Execute a query and optionally fetch results"""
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