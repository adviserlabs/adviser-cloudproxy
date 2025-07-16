import stripe
from django.conf import settings
from ..utils.logger import get_structured_logger

logger = get_structured_logger()

class StripeService:
    """Utility service for Stripe payment processing."""

    _instance = None

    @classmethod
    def get_instance(cls):
        """Returns a singleton instance of StripeService."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        """Initialize the Stripe service with API key from settings."""
        stripe_key = getattr(settings, 'STRIPE_SECRET_KEY', None)

        if not stripe_key:
            logger.error("STRIPE_SECRET_KEY not found in settings", operation="stripe_init", service="stripe")
            raise ValueError("STRIPE_SECRET_KEY not found in settings")

        stripe.api_key = stripe_key
        logger.debug("Stripe service initialized", operation="stripe_init", service="stripe")

    def create_payment_method(self, card_number, exp_month, exp_year, cvc, name, email):
        """Create a new payment method in Stripe."""
        try:
            payment_method = stripe.PaymentMethod.create(
                type="card",
                card={
                    "number": card_number,
                    "exp_month": exp_month,
                    "exp_year": exp_year,
                    "cvc": cvc,
                },
                billing_details={
                    "name": name,
                    "email": email,
                },
            )
            return payment_method
        except stripe.error.StripeError as e:
            logger.error("Stripe payment method creation failed", operation="create_payment_method", service="stripe", error=str(e), customer_email=email)
            raise

    def attach_payment_method(self, payment_method_id, customer_id):
        """Attach a payment method to a customer in Stripe."""
        try:
            return stripe.PaymentMethod.attach(
                payment_method_id,
                customer=customer_id,
            )
        except stripe.error.StripeError as e:
            logger.error("Stripe payment method attachment failed", operation="attach_payment_method", service="stripe", error=str(e), payment_method_id=payment_method_id, customer_id=customer_id)
            raise

    def detach_payment_method(self, payment_method_id):
        """Detach a payment method from a customer in Stripe."""
        try:
            return stripe.PaymentMethod.detach(payment_method_id)
        except stripe.error.StripeError as e:
            logger.error("Stripe payment method detachment failed", operation="detach_payment_method", service="stripe", error=str(e), payment_method_id=payment_method_id)
            raise

    def list_payment_methods(self, customer_id, type="card"):
        """List all payment methods for a customer in Stripe."""
        try:
            return stripe.PaymentMethod.list(
                customer=customer_id,
                type=type,
            )
        except stripe.error.StripeError as e:
            logger.error("Stripe payment method listing failed", operation="list_payment_methods", service="stripe", error=str(e), customer_id=customer_id, type=type)
            raise

    def get_customer(self, customer_id):
        """Get a customer from Stripe."""
        try:
            return stripe.Customer.retrieve(customer_id)
        except stripe.error.StripeError as e:
            logger.error("Stripe customer retrieval failed", operation="get_customer", service="stripe", error=str(e), customer_id=customer_id)
            raise

    def create_customer(self, email, name):
        """Create a new customer in Stripe."""
        try:
            return stripe.Customer.create(
                email=email,
                name=name,
            )
        except stripe.error.StripeError as e:
            logger.error("Stripe customer creation failed", operation="create_customer", service="stripe", error=str(e), customer_email=email)
            raise