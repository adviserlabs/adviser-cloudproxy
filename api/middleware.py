import threading
import time

from api.utils.logger import get_structured_logger


logger = get_structured_logger()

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
        set_current_request_id(request.headers.get('X-Request-ID'))

        # Log the request path
        if not request.path == "/api/health/":
            logger.debug(
                "REQUEST STARTED",
                method=request.method,
                path=request.path,
                headers=dict(request.headers),
                remote_addr=request.META.get('REMOTE_ADDR'),
            )

        # Process the request
        response = self.get_response(request)

        # Log response details
        if not (request.path == "/api/health/" and response.status_code == 200):
            logger.debug(
                "REQUEST FINISHED",
                method=request.method,
                path=request.path,
                status_code=response.status_code,
                duration_seconds=round(time.time() - start_time, 2),
                content_length=response.get('Content-Length')
            )

        # Clear request ID after request
        set_current_request_id(None)

        return response
