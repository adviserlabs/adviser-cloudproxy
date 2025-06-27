import time
import threading
from .utils.logger import LoggerSingleton

logger = LoggerSingleton.get_logger()

# Thread-local storage for request ID
_local = threading.local()

def get_current_request_id():
    """Get the current request ID from thread-local storage."""
    return getattr(_local, 'request_id', None)

def set_current_request_id(request_id):
    """Set the current request ID in thread-local storage."""
    _local.request_id = request_id

class RequestLoggingMiddleware:
    """Middleware to log request details and capture request ID."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start_time = time.time()

        # Capture X-Request-ID header
        request_id = request.headers.get('X-Request-ID')
        set_current_request_id(request_id)

        # Log the request path
        logger.debug(f"REQUEST STARTED: {request.method} {request.path}")
        logger.debug(f"REQUEST HEADERS: {dict(request.headers)}")

        # Process the request
        response = self.get_response(request)

        # Log response details
        duration = time.time() - start_time
        logger.debug(f"REQUEST FINISHED: {request.method} {request.path} - Status {response.status_code} in {duration:.2f}s")

        # Clear request ID after request
        set_current_request_id(None)

        return response