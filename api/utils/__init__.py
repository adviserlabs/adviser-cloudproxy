from api.utils.logger import StructuredLogger
from ..models import User


def get_user_id_from_request(logger: StructuredLogger, request):
    """
    Helper function to get the user ID from the request.
    Handles both original string token and new token object with payload.
    """
    # Enhanced debugging for auth issues
    logger.debug("get_user_id_from_request - Request details", operation="user_id_extraction", service="auth", headers=dict(request.headers), auth_type=str(type(request.auth)), auth=str(request.auth), user_type=str(type(request.user)), user=str(request.user))

    try:
        # If request.auth has a payload attribute, use it
        if hasattr(request.auth, 'payload') and request.auth.payload and 'sub' in request.auth.payload:
            return request.auth.payload.get('sub')

        # If we have a user with an ID, use it
        if hasattr(request.user, 'id') and request.user.id:
            return request.user.id

        # If all else fails, look for any potential identifier in the auth object
        if request.auth:
            if isinstance(request.auth, dict) and 'sub' in request.auth:
                return request.auth.get('sub')

            # For JWTToken objects
            if hasattr(request.auth, 'token') and hasattr(request.auth, 'payload'):
                if request.auth.payload and 'sub' in request.auth.payload:
                    return request.auth.payload.get('sub')

        # No user ID found
        logger.error("Could not extract user ID from request", operation="user_id_extraction", service="auth")
        return None
    except Exception as e:
        logger.error("Error in get_user_id_from_request", operation="user_id_extraction", service="auth", error=str(e))
        # Return None so the calling code can handle the error
        return None

def get_user_from_request(logger: StructuredLogger, request):
    user_id = get_user_id_from_request(logger, request)

    if not user_id:
        return None

    try:
        return User.objects.get(id=user_id)
    except User.DoesNotExist as e:
        logger.error("User not found", operation="user_id_extraction", service="auth", error=str(e))
        return None

def get_org_from_request(logger: StructuredLogger, request):
    user_id = get_user_id_from_request(logger, request)

    if not user_id:
        return None

    try:
        user = User.objects.select_related('org').get(id=user_id)
        return user.org
    except User.DoesNotExist as e:
        logger.error("User not found", operation="org_id_extraction", service="auth", error=str(e))
        return None
