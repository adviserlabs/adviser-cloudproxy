from functools import wraps
from django.http import JsonResponse
from rest_framework import status
from api.utils.logger import LoggerSingleton

def check_required_permission(required_permissions):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            logger = LoggerSingleton.get_logger()
            logger.debug(f"Checking permissions for path: {request.path}")

            try:
                # This assumes that authentication middleware has run
                token_payload = getattr(request.auth, 'payload', None)

                if not token_payload:
                    logger.warning("No token payload found in request.auth")
                    return JsonResponse(
                        {"message": "Authentication credentials were not provided or invalid."},
                        status=status.HTTP_403_FORBIDDEN
                    )

                permissions = token_payload.get("permissions", [])
                logger.debug(f"User permissions: {permissions}")

                if not all(perm in permissions for perm in required_permissions):
                    logger.warning(f"User lacks required permissions: {required_permissions}")
                    return JsonResponse(
                        {"message": "You do not have permission to perform this action."},
                        status=status.HTTP_403_FORBIDDEN
                    )

                return view_func(request, *args, **kwargs)

            except Exception as e:
                logger.error(f"Permission check failed: {str(e)}")
                return JsonResponse(
                    {"message": "Internal server error during permission check."},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )

        return _wrapped_view
    return decorator
