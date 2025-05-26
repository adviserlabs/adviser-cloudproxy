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
        logger.info(f"checkActivatedUser User ID: {user_id}")

        if not user_id:
            return JsonResponse({"error": "User not authenticated"}, status=401)

        try:
            user = User.objects.filter(id=user_id).first()
            if not user:
                return JsonResponse({"error": "User not found"}, status=400)

            if user.status == "ACTIVE":
                return view_func(request, *args, **kwargs)

            token = auth_utils.get_management_token()
            auth_user = auth_utils.get_user_by_email(user.email, token)

            if auth_user.get("email_verified"):
                user.status = "ACTIVE"
                user.save()
                return view_func(request, *args, **kwargs)
            else:
                return JsonResponse({"error": "User email is not verified"}, status=400)

        except Exception as e:
            logger.error(f"Middleware error: {e}")
            return JsonResponse({"error": "Failed to check user activation"}, status=500)

    return _wrapped_view
