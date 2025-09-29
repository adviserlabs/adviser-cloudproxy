# middleware/check_activated_user.py

import logging
import os
import requests
from functools import wraps
from django.http import JsonResponse

from api.utils.logger import get_structured_logger
from ..models import User  # Adjust import based on your actual model location
from ..utils import get_user_id_from_request  # Adjust import based on your actual utility location
from ..utils import auth_utils


def check_activated_user(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        logger = get_structured_logger()
        user_id = get_user_id_from_request(logger, request)
        logger.info("checkActivatedUser middleware triggered", extra={
            "operation": "check_activated_user",
            "middleware": "check_activated_user",
            "user_id": user_id,
            "request_path": request.path,
            "request_method": request.method
        })

        if not user_id:
            logger.warning("checkActivatedUser: No user_id found in request", extra={
                "operation": "check_activated_user",
                "middleware": "check_activated_user",
                "error": "no_user_id",
                "request_path": request.path
            })
            return JsonResponse({"error": "User not authenticated"}, status=401)

        try:
            user = User.objects.filter(id=user_id).first()
            if not user:
                logger.error("checkActivatedUser: User not found in database", extra={
                    "operation": "check_activated_user",
                    "middleware": "check_activated_user",
                    "user_id": user_id,
                    "error": "user_not_found"
                })
                return JsonResponse({"error": "User not found"}, status=400)

            logger.debug("checkActivatedUser: Found user with status", extra={
                "operation": "check_activated_user",
                "middleware": "check_activated_user",
                "user_id": user_id,
                "user_email": user.email,
                "user_status": user.status
            })

            if user.status == "ACTIVE":
                logger.debug("checkActivatedUser: User is already ACTIVE, proceeding", extra={
                    "operation": "check_activated_user",
                    "middleware": "check_activated_user",
                    "user_id": user_id,
                    "user_email": user.email,
                    "user_status": user.status
                })
                return view_func(request, *args, **kwargs)

            logger.debug("checkActivatedUser: User status is not ACTIVE, checking Auth0 email verification", extra={
                "operation": "check_activated_user",
                "middleware": "check_activated_user",
                "user_id": user_id,
                "user_email": user.email,
                "user_status": user.status,
                "auth0_check": True
            })

            logger.debug("checkActivatedUser: Getting Auth0 management token", extra={
                "operation": "check_activated_user",
                "middleware": "check_activated_user",
                "user_id": user_id,
                "auth0_action": "get_management_token"
            })
            token = auth_utils.get_management_token()
            logger.debug("checkActivatedUser: Fetching Auth0 user data", extra={
                "operation": "check_activated_user",
                "middleware": "check_activated_user",
                "user_id": user_id,
                "user_email": user.email,
                "auth0_action": "get_user_by_email"
            })
            auth_user = auth_utils.get_user_by_email(user.email, token)
            logger.debug("checkActivatedUser: Auth0 user data retrieved", extra={
                "operation": "check_activated_user",
                "middleware": "check_activated_user",
                "user_id": user_id,
                "user_email": user.email,
                "auth0_user_data": auth_user
            })

            email_verified = auth_user.get("email_verified")
            logger.debug("checkActivatedUser: Auth0 email_verified status", extra={
                "operation": "check_activated_user",
                "middleware": "check_activated_user",
                "user_id": user_id,
                "user_email": user.email,
                "email_verified": email_verified
            })

            if email_verified:
                logger.debug("checkActivatedUser: Email verified, updating user status to ACTIVE", extra={
                    "operation": "check_activated_user",
                    "middleware": "check_activated_user",
                    "user_id": user_id,
                    "user_email": user.email,
                    "status_change": "inactive_to_active"
                })
                user.status = "ACTIVE"
                user.save()
                logger.debug("checkActivatedUser: User status updated to ACTIVE, proceeding to view", extra={
                    "operation": "check_activated_user",
                    "middleware": "check_activated_user",
                    "user_id": user_id,
                    "user_email": user.email,
                    "user_status": "ACTIVE",
                    "status_updated": True
                })
                return view_func(request, *args, **kwargs)
            else:
                logger.warning("checkActivatedUser: User email is not verified in Auth0", extra={
                    "operation": "check_activated_user",
                    "middleware": "check_activated_user",
                    "user_id": user_id,
                    "user_email": user.email,
                    "email_verified": False,
                    "error": "email_not_verified"
                })
                return JsonResponse({"error": "User email is not verified"}, status=400)

        except Exception as e:
            logger.error("checkActivatedUser middleware error", extra={
                "operation": "check_activated_user",
                "middleware": "check_activated_user",
                "user_id": user_id,
                "error": str(e),
                "exception_type": e.__class__.__name__
            })
            return JsonResponse({"error": "Failed to check user activation"}, status=500)

    return _wrapped_view
