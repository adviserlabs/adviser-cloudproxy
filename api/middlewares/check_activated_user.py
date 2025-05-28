# middleware/check_activated_user.py

import logging
import os
import requests
from functools import wraps
from django.http import JsonResponse

from api.utils.logger import LoggerSingleton
from ..models import User  # Adjust import based on your actual model location
from ..utils import get_user_id_from_request  # Adjust import based on your actual utility location
from ..utils import auth_utils


def check_activated_user(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        logger = LoggerSingleton.get_logger()
        user_id = get_user_id_from_request(request)
        logger.info(f"checkActivatedUser middleware triggered for User ID: {user_id}")
        logger.debug(f"Request path: {request.path}, method: {request.method}")

        if not user_id:
            logger.warning("checkActivatedUser: No user_id found in request")
            return JsonResponse({"error": "User not authenticated"}, status=401)

        try:
            user = User.objects.filter(id=user_id).first()
            if not user:
                logger.error(f"checkActivatedUser: User {user_id} not found in database")
                return JsonResponse({"error": "User not found"}, status=400)
            
            logger.debug(f"checkActivatedUser: Found user {user.email} with status: '{user.status}'")

            if user.status == "ACTIVE":
                logger.debug(f"checkActivatedUser: User {user.email} is already ACTIVE, proceeding")
                return view_func(request, *args, **kwargs)
            
            logger.debug(f"checkActivatedUser: User {user.email} status is '{user.status}', checking Auth0 email verification")

            logger.debug(f"checkActivatedUser: Getting Auth0 management token")
            token = auth_utils.get_management_token()
            logger.debug(f"checkActivatedUser: Fetching Auth0 user data for {user.email}")
            auth_user = auth_utils.get_user_by_email(user.email, token)
            logger.debug(f"checkActivatedUser: Auth0 user data: {auth_user}")

            email_verified = auth_user.get("email_verified")
            logger.debug(f"checkActivatedUser: Auth0 email_verified status for {user.email}: {email_verified}")
            
            if email_verified:
                logger.debug(f"checkActivatedUser: Email verified, updating user {user.email} status to ACTIVE")
                user.status = "ACTIVE"
                user.save()
                logger.debug(f"checkActivatedUser: User {user.email} status updated to ACTIVE, proceeding to view")
                return view_func(request, *args, **kwargs)
            else:
                logger.warning(f"checkActivatedUser: User {user.email} email is not verified in Auth0")
                return JsonResponse({"error": "User email is not verified"}, status=400)

        except Exception as e:
            logger.error(f"checkActivatedUser middleware error for user {user_id}: {e}")
            logger.debug(f"checkActivatedUser exception details: {e.__class__.__name__}: {str(e)}")
            return JsonResponse({"error": "Failed to check user activation"}, status=500)

    return _wrapped_view
