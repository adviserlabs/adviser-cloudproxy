def get_user_id_from_request(request):
    """
    Helper function to get the user ID from the request.
    Handles both original string token and new token object with payload.
    """
    from .logger import LoggerSingleton
    logger = LoggerSingleton.get_logger()
    
    try:
        # Print detailed debugging info
        logger.debug(f"Request auth type: {type(request.auth)}")
        logger.debug(f"Request auth: {request.auth}")
        logger.debug(f"Request user type: {type(request.user)}")
        logger.debug(f"Request user: {request.user}")
        if hasattr(request.user, 'id'):
            logger.debug(f"Request user.id: {request.user.id}")
        
        # If request.auth has a payload attribute, use it
        if hasattr(request.auth, 'payload') and request.auth.payload and 'sub' in request.auth.payload:
            user_id = request.auth.payload.get('sub')
            logger.debug(f"Using request.auth.payload.get('sub'): {user_id}")
            return user_id
        
        # If we have a user with an ID, use it
        if hasattr(request.user, 'id') and request.user.id:
            user_id = request.user.id
            logger.debug(f"Using request.user.id: {user_id}")
            return user_id
            
        # If all else fails, look for any potential identifier in the auth object
        if request.auth:
            if isinstance(request.auth, dict) and 'sub' in request.auth:
                user_id = request.auth.get('sub')
                logger.debug(f"Using request.auth['sub']: {user_id}")
                return user_id
                
            # For JWTToken objects
            if hasattr(request.auth, 'token') and hasattr(request.auth, 'payload'):
                if request.auth.payload and 'sub' in request.auth.payload:
                    user_id = request.auth.payload.get('sub')
                    logger.debug(f"Using request.auth.payload['sub']: {user_id}")
                    return user_id
        
        # No user ID found
        logger.error("Could not extract user ID from request")
        return None
    except Exception as e:
        logger.error(f"Error in get_user_id_from_request: {str(e)}")
        import traceback
        logger.error(f"Traceback: {traceback.format_exc()}")
        # Return None so the calling code can handle the error
        return None