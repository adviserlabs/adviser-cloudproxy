from .logger import get_structured_logger

def get_user_id_from_request(request):
    """
    Helper function to get the user ID from the request.
    Handles both original string token and new token object with payload.
    """
    logger = get_structured_logger()

    # Enhanced debugging for auth issues
    logger.debug("get_user_id_from_request - Request details", operation="user_id_extraction", service="auth", path=request.path, method=request.method, headers=dict(request.headers), auth_type=str(type(request.auth)), auth=str(request.auth), user_type=str(type(request.user)), user=str(request.user))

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

def get_org_id_from_request(request):
    from ..models import User
    logger = get_structured_logger()

    user_id = get_user_id_from_request(request)

    if not user_id:
        return None

    try:
        user = User.objects.select_related('org').get(id=user_id)
        return user.org.id
    except User.DoesNotExist as e:
        logger.error("Error in get_org_id_from_request", operation="org_id_extraction", service="auth", error=str(e))
        return None
