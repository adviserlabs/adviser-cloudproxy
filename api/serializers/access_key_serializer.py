from rest_framework import serializers

class AccessKeyResponseSerializer(serializers.Serializer):
    """Serializer for AWS credentials response"""
    accessKeyId = serializers.CharField()
    secretAccessKey = serializers.CharField()
    sessionToken = serializers.CharField()
    expiration = serializers.DateTimeField(required=False)