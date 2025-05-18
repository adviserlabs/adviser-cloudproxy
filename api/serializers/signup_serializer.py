from rest_framework import serializers
from django.core.validators import EmailValidator, RegexValidator
import re

class PasswordValidator:
    """Custom password validator that ensures password meets complexity requirements.
    
    Checks all criteria at once and returns all errors in a single validation error.
    """
    
    def __call__(self, value):
        errors = []
        
        if len(value) < 8:
            errors.append("Password must be at least 8 characters long")
        if len(value) > 200:
            errors.append("Password must be at most 200 characters long")
        if not re.search(r'[A-Z]', value):
            errors.append("Password must contain at least one uppercase letter")
        if not re.search(r'[a-z]', value):
            errors.append("Password must contain at least one lowercase letter")
        if not re.search(r'[0-9]', value):
            errors.append("Password must contain at least one digit")
        if not re.search(r'[!@#$%^&*(),.?":{}|<>\-]', value):
            errors.append("Password must contain at least one special character (including dash '-')")
        if re.search(r'\s', value):
            errors.append("Password must not contain spaces")
        if errors:
            raise serializers.ValidationError(errors)
            
        return value

class SignupRequestSerializer(serializers.Serializer):
    """Serializer for user signup request."""
    name = serializers.CharField(required=True)
    email = serializers.EmailField(required=True, validators=[EmailValidator()])
    password = serializers.CharField(
        required=True, 
        write_only=True,
        validators=[PasswordValidator()]
    )
    passwordConfirmation = serializers.CharField(required=True, write_only=True)
    organization = serializers.CharField(required=True)
    
    def validate(self, data):
        """Validate that passwordConfirmation matches password."""
        if data['password'] != data['passwordConfirmation']:
            raise serializers.ValidationError({
                "passwordConfirmation": "Password confirmation does not match password"
            })
        return data

class UserOrganizationSerializer(serializers.Serializer):
    """Serializer for organization response data."""
    name = serializers.CharField()
    stripe_customer_id = serializers.CharField(required=False, allow_null=True)
    admin_email = serializers.EmailField()

class UserResponseSerializer(serializers.Serializer):
    """Serializer for user response data."""
    id = serializers.CharField()
    email = serializers.EmailField()
    name = serializers.CharField()
    status = serializers.CharField()
    organization = UserOrganizationSerializer()

class SignupResponseSerializer(serializers.Serializer):
    """Serializer for signup response."""
    message = serializers.CharField()
    user = UserResponseSerializer()
