from rest_framework import serializers
from django.core.validators import MinLengthValidator, MaxLengthValidator

class PaymentMethodRequestSerializer(serializers.Serializer):
    """Serializer for payment method creation requests."""
    card_number = serializers.CharField(
        required=True,
        validators=[MinLengthValidator(limit_value=13), MaxLengthValidator(limit_value=19)]
    )
    exp_month = serializers.IntegerField(required=True, min_value=1, max_value=12)
    exp_year = serializers.IntegerField(required=True, min_value=2023)
    cvc = serializers.CharField(required=True, validators=[MinLengthValidator(limit_value=3), MaxLengthValidator(limit_value=4)])
    name = serializers.CharField(required=True)
    email = serializers.EmailField(required=True)

class PaymentMethodResponseSerializer(serializers.Serializer):
    """Serializer for payment method response data."""
    id = serializers.CharField()
    card = serializers.JSONField()
    billing_details = serializers.JSONField()
    customer = serializers.CharField()
    type = serializers.CharField()

class PaymentMethodListSerializer(serializers.Serializer):
    """Serializer for payment method list response."""
    payment_methods = serializers.ListField(
        child=serializers.JSONField(),
        allow_empty=True
    )