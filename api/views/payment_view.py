import stripe
import json
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status, serializers
from rest_framework.exceptions import ValidationError, NotFound, PermissionDenied
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiResponse
from ..utils.logger import get_structured_logger
from ..models import User, Organization
from ..utils.stripe_utils import StripeService
from ..serializers.payment_serializer import (
    PaymentMethodRequestSerializer,
    PaymentMethodResponseSerializer,
    PaymentMethodListSerializer
)
from ..middlewares.check_activated_user import check_activated_user
from django.utils.decorators import method_decorator

logger = get_structured_logger()

class OrganizationPaymentMethodView(APIView):
    """Endpoint to manage payment methods for an organization."""
    permission_classes = [IsAuthenticated]

    @extend_schema(
        description="Get all payment methods for the current organization",
        responses={
            200: PaymentMethodListSerializer,
            403: OpenApiResponse(description="Permission denied"),
            404: OpenApiResponse(description="User or organization not found"),
            500: OpenApiResponse(description="Internal server error"),
        }
    )
    @method_decorator(check_activated_user)
    def get(self, request):
        """Get all payment methods for the current organization."""
        user_id = request.user.id

        try:
            # Get user's organization using Django ORM
            try:
                user = User.objects.select_related('org').get(id=user_id)
            except User.DoesNotExist:
                return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)

            # Get the organization's Stripe customer ID
            stripe_customer_id = user.org.stripe_customer_id

            if not stripe_customer_id:
                # If the organization doesn't have a Stripe customer ID, return empty list
                return Response({"payment_methods": []}, status=status.HTTP_200_OK)

            # Get the payment methods from Stripe
            stripe_service = StripeService.get_instance()
            payment_methods = stripe_service.list_payment_methods(stripe_customer_id)

            # Process the payment methods to return only the required fields
            processed_payment_methods = []

            for pm in payment_methods.data:
                processed_payment_methods.append({
                    "id": pm.id,
                    "last4": pm.card.last4,
                    "brand": pm.card.brand,
                    "exp_month": pm.card.exp_month,
                    "exp_year": pm.card.exp_year,
                    "name": pm.billing_details.name,
                    "email": pm.billing_details.email
                })

            return Response({"payment_methods": processed_payment_methods}, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(
                "Error getting payment methods",
                error=str(e),
                user_id=user_id,
                stripe_customer_id=stripe_customer_id if 'stripe_customer_id' in locals() else None
            )
            return Response({"error": "Internal Server Error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @extend_schema(
        description="Create a new payment method for the current organization",
        request=PaymentMethodRequestSerializer,
        responses={
            200: PaymentMethodResponseSerializer,
            400: OpenApiResponse(description="Bad request"),
            403: OpenApiResponse(description="User is not an admin"),
            404: OpenApiResponse(description="User or organization not found"),
            409: OpenApiResponse(description="Organization already has a payment method"),
            500: OpenApiResponse(description="Internal server error"),
        }
    )
    @method_decorator(check_activated_user)
    def post(self, request):
        """Create a new payment method for the current organization."""
        serializer = PaymentMethodRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({"error": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

        card_number = serializer.validated_data.get('card_number')
        exp_month = serializer.validated_data.get('exp_month')
        exp_year = serializer.validated_data.get('exp_year')
        cvc = serializer.validated_data.get('cvc')
        name = serializer.validated_data.get('name')
        email = serializer.validated_data.get('email')

        # Get the user ID from the authenticated request
        user_id = request.user.id

        try:
            # Get user's organization using Django ORM
            try:
                user = User.objects.select_related('org').get(id=user_id)
            except User.DoesNotExist:
                return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)

            # Check if the user is an admin (admin_email matches user email)
            if user.email != user.org.admin_email:
                logger.error("User is not an admin of their organization", user_id=user_id, user_email=user.email, org_id=user.org.id, org_name=user.org.name, admin_email=user.org.admin_email)
                return Response(
                    {"error": "Only organization admins can add payment methods"},
                    status=status.HTTP_403_FORBIDDEN
                )

            # Get or create a Stripe customer ID for the organization
            stripe_customer_id = user.org.stripe_customer_id
            stripe_service = StripeService.get_instance()

            if not stripe_customer_id:
                # Create a new Stripe customer
                customer = stripe_service.create_customer(
                    email=user.org.admin_email,
                    name=user.org.name
                )

                stripe_customer_id = customer.id

                # Update the organization with the new Stripe customer ID using Django ORM
                user.org.stripe_customer_id = stripe_customer_id
                user.org.save()

                logger.info("Created Stripe customer for organization", org_id=user.org.id, org_name=user.org.name, stripe_customer_id=stripe_customer_id, user_id=user_id)

            # Check if the organization already has a payment method
            payment_methods = stripe_service.list_payment_methods(stripe_customer_id)

            if payment_methods.data:
                return Response(
                    {"error": "Organization already has a payment method. Only one is allowed."},
                    status=status.HTTP_409_CONFLICT
                )

            # Create a new payment method in Stripe
            payment_method = stripe_service.create_payment_method(
                card_number=card_number,
                exp_month=exp_month,
                exp_year=exp_year,
                cvc=cvc,
                name=name,
                email=email
            )

            # Attach the payment method to the customer
            attached_payment_method = stripe_service.attach_payment_method(
                payment_method_id=payment_method.id,
                customer_id=stripe_customer_id
            )

            # Return the attached payment method
            return Response(attached_payment_method, status=status.HTTP_200_OK)

        except stripe.error.CardError as e:
            # Handle card errors
            logger.error(
                "Card error during payment method creation",
                error=str(e),
                user_id=user_id,
                org_id=user_data["org_id"] if 'user_data' in locals() else None,
                stripe_customer_id=stripe_customer_id if 'stripe_customer_id' in locals() else None
            )
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except stripe.error.StripeError as e:
            # Handle Stripe API errors
            logger.error(
                "Stripe API error during payment method creation",
                error=str(e),
                user_id=user_id,
                org_id=user_data["org_id"] if 'user_data' in locals() else None,
                stripe_customer_id=stripe_customer_id if 'stripe_customer_id' in locals() else None
            )
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except Exception as e:
            logger.error(
                "Error creating payment method",
                error=str(e),
                user_id=user_id,
                org_id=user_data["org_id"] if 'user_data' in locals() else None,
                stripe_customer_id=stripe_customer_id if 'stripe_customer_id' in locals() else None
            )
            return Response({"error": "Internal Server Error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
