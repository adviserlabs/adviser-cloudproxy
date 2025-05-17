from rest_framework import serializers
from django.core.validators import EmailValidator

class InviteRequestSerializer(serializers.Serializer):
    """Serializer for invite request data."""
    name = serializers.CharField(required=True)
    email = serializers.EmailField(required=True, validators=[EmailValidator()])

class InviteResponseSerializer(serializers.Serializer):
    """Serializer for invite response data."""
    message = serializers.CharField()
    user = serializers.JSONField()