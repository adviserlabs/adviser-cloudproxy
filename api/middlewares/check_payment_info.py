# middleware/check_payment_info.py

import logging
import os

from api.utils.logger import get_structured_logger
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
        logger = get_structured_logger()
        logger.info("Checking for payment info", extra={
            "operation": "check_payment_info",
            "middleware": "check_payment_info",
            "request_path": request.path
        })
        token_payload = getattr(request.auth, 'payload', None)
        if not token_payload:
            logger.warning("No token payload found in request.auth", extra={
                "operation": "check_payment_info",
                "middleware": "check_payment_info",
                "error": "no_token_payload",
                "request_path": request.path
            })
            return JsonResponse(
                {"message": "Authentication credentials were not provided or invalid."},
                status=status.HTTP_403_FORBIDDEN
            )
        permissions = token_payload.get("permissions", [])
        user_id = get_user_id_from_request(logger, request)
        logger.info("User payment info check initiated", extra={
            "operation": "check_payment_info",
            "middleware": "check_payment_info",
            "user_id": user_id,
            "user_permissions": permissions,
            "aws_permission_required": AWS_PERMISSION_GET_ACCESS_KEY
        })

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

            # Check if payment validation is bypassed for this organization
            if organization.bypass_payment_validation:
                logger.info("Payment validation bypassed for organization", extra={
                    "operation": "check_payment_info",
                    "middleware": "check_payment_info",
                    "user_id": user_id,
                    "org_id": organization.id,
                    "org_name": organization.name,
                    "reason": "bypass_payment_validation_enabled"
                })
                return view_func(request, *args, **kwargs)

            stripe_service = stripe_utils.StripeService.get_instance()
            payment_methods = stripe_service.list_payment_methods(organization.stripe_customer_id)

            clusters = Cluster.objects.filter(org_id=organization.id)
            total_cluster_minutes = calculate_total_cluster_minutes(clusters)
            logger.info("Total cluster minutes calculated", extra={
                "operation": "check_payment_info",
                "middleware": "check_payment_info",
                "user_id": user_id,
                "total_cluster_minutes": total_cluster_minutes,
                "org_id": organization.id
            })

            free_cluster_minutes = int(os.getenv("FREE_CLUSTER_MINUTES", "300"))
            logger.info("Free cluster minutes limit", extra={
                "operation": "check_payment_info",
                "middleware": "check_payment_info",
                "user_id": user_id,
                "free_cluster_minutes": free_cluster_minutes,
                "total_cluster_minutes": total_cluster_minutes,
                "payment_methods_count": len(payment_methods["data"]),
                "exceeds_free_limit": total_cluster_minutes > free_cluster_minutes
            })

            if len(payment_methods["data"]) == 0 and total_cluster_minutes > free_cluster_minutes:
                return JsonResponse({
                    "error": f"You have used {total_cluster_minutes} cluster minutes which exceeds the maximum cluster minutes allowed for free trial. Please set up a payment method using command `adviser billing create` before running a job."
                }, status=402)

            return view_func(request, *args, **kwargs)

        except Exception as e:
            logger.error("check_payment_info middleware failed", extra={
                "operation": "check_payment_info",
                "middleware": "check_payment_info",
                "user_id": user_id,
                "error": str(e),
                "exception_type": e.__class__.__name__
            })
            return JsonResponse({"error": "Internal Server Error"}, status=500)

    return _wrapped_view
