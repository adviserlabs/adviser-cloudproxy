from functools import wraps
from django.http import JsonResponse

from api.utils.logger import LoggerSingleton

def check_payment_info(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        logger = LoggerSingleton.get_logger()
        logger.debug(f"TODO - Checking if payment is set up: {request.path}")
        # TODO: Implement logic for check payment info
        return view_func(request, *args, **kwargs)
    return _wrapped_view