from functools import wraps
from django.http import JsonResponse

from api.utils.logger import LoggerSingleton

def check_required_permission(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        logger = LoggerSingleton.get_logger()
        logger.debug(f"TODO - Checking permission: {request.path}")
        # TODO: Implement logic for check required permission
        return view_func(request, *args, **kwargs)
    return _wrapped_view