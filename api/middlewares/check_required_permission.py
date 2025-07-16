from functools import wraps
from django.http import JsonResponse
from rest_framework import status
from api.utils.logger import get_structured_logger

def check_required_permission(required_permissions):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            logger = get_structured_logger()
            logger.debug("Checking permissions for path", extra={
                "operation": "check_permissions",
                "middleware": "check_required_permission",
                "request_path": request.path,
                "required_permissions": required_permissions
            })

            try:
                # This assumes that authentication middleware has run
                token_payload = getattr(request.auth, 'payload', None)

                if not token_payload:
                    logger.warning("No token payload found in request.auth", extra={
                        "operation": "check_permissions",
                        "middleware": "check_required_permission",
                        "error": "no_token_payload",
                        "request_path": request.path
                    })
                    return JsonResponse(
                        {"message": "Authentication credentials were not provided or invalid."},
                        status=status.HTTP_403_FORBIDDEN
                    )

                permissions = token_payload.get("permissions", [])
                logger.debug("User permissions retrieved", extra={
                    "operation": "check_permissions",
                    "middleware": "check_required_permission",
                    "user_permissions": permissions,
                    "required_permissions": required_permissions
                })

                if not all(perm in permissions for perm in required_permissions):
                    logger.warning("User lacks required permissions", extra={
                        "operation": "check_permissions",
                        "middleware": "check_required_permission",
                        "user_permissions": permissions,
                        "required_permissions": required_permissions,
                        "missing_permissions": [perm for perm in required_permissions if perm not in permissions],
                        "error": "insufficient_permissions"
                    })
                    return JsonResponse(
                        {"message": "You do not have permission to perform this action."},
                        status=status.HTTP_403_FORBIDDEN
                    )

                return view_func(request, *args, **kwargs)

            except Exception as e:
                logger.error("Permission check failed", extra={
                    "operation": "check_permissions",
                    "middleware": "check_required_permission",
                    "error": str(e),
                    "exception_type": e.__class__.__name__,
                    "request_path": request.path
                })
                return JsonResponse(
                    {"message": "Internal server error during permission check."},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )

        return _wrapped_view
    return decorator
