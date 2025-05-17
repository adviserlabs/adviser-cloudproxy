def get_user_id_from_request(request):
    """
    Helper function to get the user ID from the request.
    Handles both original string token and new token object with payload.
    """
    if hasattr(request.auth, 'payload'):
        return request.auth.payload.get('sub')
    else:
        # Fallback to user.id which should contain the sub claim
        return request.user.id