# middleware/check_payment_info.py

import logging
import os

from api.utils.logger import LoggerSingleton
from ..utils import stripe_utils
from functools import wraps
from django.http import JsonResponse
from rest_framework import status
from ..models import User, Organization, Cluster  # Adjust as needed
from ..utils.common_utils import calculate_total_cluster_minutes
from ..utils import get_user_id_from_request

AWS_PERMISSION_GET_ACCESS_KEY = "read:aws_credentials"  # Make sure this matches your Auth0 permission

def check_payment_info(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        logger = LoggerSingleton.get_logger()
        logger.info("Checking for payment info")
        token_payload = getattr(request.auth, 'payload', None)
        if not token_payload:
            logger.warning("No token payload found in request.auth")
            return JsonResponse(
                {"message": "Authentication credentials were not provided or invalid."},
                status=status.HTTP_403_FORBIDDEN
            )
        permissions = token_payload.get("permissions", [])
        user_id = get_user_id_from_request(request)
        logger.info(f"User ID: {user_id}")
        logger.info(f"User has permissions: {permissions}")

        if AWS_PERMISSION_GET_ACCESS_KEY in permissions:
            return view_func(request, *args, **kwargs)

        try:
            user = User.objects.filter(id=user_id).first()
            if not user:
                return JsonResponse({"error": "User not found"}, status=400)

            if "@adviser.sh" in user.email.lower():
                return view_func(request, *args, **kwargs)  # Always allow adviser.sh emails

            organization = Organization.objects.filter(id=user.org_id).first()
            if not organization:
                return JsonResponse({"error": "Organization not found"}, status=400)

            stripe_service = stripe_utils.StripeService.get_instance()
            payment_methods = stripe_service.list_payment_methods(organization.stripe_customer_id)

            clusters = Cluster.objects.filter(org_id=organization.id)
            total_cluster_minutes = calculate_total_cluster_minutes(clusters)
            logger.info(f"Total cluster minutes: {total_cluster_minutes}")

            free_cluster_minutes = int(os.getenv("FREE_CLUSTER_MINUTES", "300"))
            logger.info(f"Free cluster minutes: {free_cluster_minutes}")

            if len(payment_methods["data"]) == 0 and total_cluster_minutes > free_cluster_minutes:
                return JsonResponse({
                    "error": f"You have used {total_cluster_minutes} cluster minutes which exceeds the maximum cluster minutes allowed for free trial. Please set up a payment method using command `adviser billing create` before running a job."
                }, status=402)

            return view_func(request, *args, **kwargs)

        except Exception as e:
            logger.error(f"check_payment_info middleware failed: {e}")
            return JsonResponse({"error": "Internal Server Error"}, status=500)

    return _wrapped_view
