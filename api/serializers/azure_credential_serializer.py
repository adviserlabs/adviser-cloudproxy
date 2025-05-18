from rest_framework import serializers

class AzureCredentialResponseSerializer(serializers.Serializer):
    """Serializer for Azure credentials response"""
    azureClientId = serializers.CharField()
    azureClientSecret = serializers.CharField()
    azureTenantId = serializers.CharField()
    azureSubscriptionId = serializers.CharField()