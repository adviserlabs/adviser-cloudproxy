import time
from .utils.logger import LoggerSingleton

logger = LoggerSingleton.get_logger()

class RequestLoggingMiddleware:
    """Middleware to log request details including URL resolver information."""
    
    def __init__(self, get_response):
        self.get_response = get_response
        
    def __call__(self, request):
        start_time = time.time()
        
        # Log the request path
        logger.debug(f"REQUEST STARTED: {request.method} {request.path}")
        logger.debug(f"REQUEST HEADERS: {dict(request.headers)}")
        
        # Process the request
        response = self.get_response(request)
        
        # Log response details
        duration = time.time() - start_time
        logger.debug(f"REQUEST FINISHED: {request.method} {request.path} - Status {response.status_code} in {duration:.2f}s")
        
        return response