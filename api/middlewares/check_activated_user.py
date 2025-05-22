from functools import wraps
from django.http import JsonResponse

from api.utils.logger import LoggerSingleton

def check_activated_user(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        logger = LoggerSingleton.get_logger()
        logger.debug(f"TODO - Checking if user is activated for request: {request.path}")
        # TODO: Implement logic for check activated user
        return view_func(request, *args, **kwargs)
    return _wrapped_view