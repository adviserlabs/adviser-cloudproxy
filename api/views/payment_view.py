import stripe
import json
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status, serializers
from rest_framework.exceptions import ValidationError, NotFound, PermissionDenied
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiResponse
from ..utils.logger import LoggerSingleton
from ..utils.db_utils import DatabaseConnection
from ..utils.stripe_utils import StripeService
from ..serializers.payment_serializer import (
    PaymentMethodRequestSerializer,
    PaymentMethodResponseSerializer,
    PaymentMethodListSerializer
)
from ..middlewares.check_activated_user import check_activated_user
from django.utils.decorators import method_decorator

logger = LoggerSingleton.get_logger()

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
            # Get user's organization
            query = """
            SELECT u.id, u.email, u.name, o.id as org_id, o.name as org_name, 
                   o.stripe_customer_id, o.admin_email
            FROM user u
            JOIN organization o ON u.org_id = o.id
            WHERE u.id = %s
            """
            
            user_data = DatabaseConnection.execute_query(query, (user_id,), fetch_one=True)
            
            if not user_data:
                return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)
            
            # Get the organization's Stripe customer ID
            stripe_customer_id = user_data.get("stripe_customer_id")
            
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
            logger.error(f"Error getting payment methods: {str(e)}")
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
            # Get user's organization
            query = """
            SELECT u.id, u.email, u.name, o.id as org_id, o.name as org_name, 
                   o.stripe_customer_id, o.admin_email
            FROM user u
            JOIN organization o ON u.org_id = o.id
            WHERE u.id = %s
            """
            
            user_data = DatabaseConnection.execute_query(query, (user_id,), fetch_one=True)
            
            if not user_data:
                return Response({"error": "User not found"}, status=status.HTTP_404_NOT_FOUND)
            
            # Check if the user is an admin (admin_email matches user email)
            if user_data["email"] != user_data["admin_email"]:
                logger.error(f"User {user_id} is not an admin of their organization")
                return Response(
                    {"error": "Only organization admins can add payment methods"}, 
                    status=status.HTTP_403_FORBIDDEN
                )
            
            # Get or create a Stripe customer ID for the organization
            stripe_customer_id = user_data.get("stripe_customer_id")
            stripe_service = StripeService.get_instance()
            
            if not stripe_customer_id:
                # Create a new Stripe customer
                customer = stripe_service.create_customer(
                    email=user_data["admin_email"],
                    name=user_data["org_name"]
                )
                
                stripe_customer_id = customer.id
                
                # Update the organization with the new Stripe customer ID
                update_query = """
                UPDATE organization SET stripe_customer_id = %s WHERE id = %s
                """
                
                DatabaseConnection.execute_query(update_query, (stripe_customer_id, user_data["org_id"]))
                
                logger.info(f"Created Stripe customer for organization {user_data['org_id']}: {stripe_customer_id}")
            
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
            logger.error(f"Card error: {str(e)}")
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except stripe.error.StripeError as e:
            # Handle Stripe API errors
            logger.error(f"Stripe error: {str(e)}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        except Exception as e:
            logger.error(f"Error creating payment method: {str(e)}")
            return Response({"error": "Internal Server Error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)