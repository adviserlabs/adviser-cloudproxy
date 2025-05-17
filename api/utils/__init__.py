def get_user_id_from_request(request):
    """
    Helper function to get the user ID from the request.
    Handles both original string token and new token object with payload.
    """
    from .logger import LoggerSingleton
    logger = LoggerSingleton.get_logger()
    
    # Enhanced debugging for auth issues
    logger.debug(f"get_user_id_from_request - Path: {request.path}")
    logger.debug(f"get_user_id_from_request - Method: {request.method}")
    logger.debug(f"get_user_id_from_request - Headers: {dict(request.headers)}")
    logger.debug(f"get_user_id_from_request - Auth type: {type(request.auth)}")
    logger.debug(f"get_user_id_from_request - Auth: {request.auth}")
    logger.debug(f"get_user_id_from_request - User type: {type(request.user)}")
    logger.debug(f"get_user_id_from_request - User: {request.user}")
    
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
        logger.error("Could not extract user ID from request")
        return None
    except Exception as e:
        logger.error(f"Error in get_user_id_from_request: {str(e)}")
        # Return None so the calling code can handle the error
        return None