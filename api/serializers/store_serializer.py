from rest_framework import serializers
from drf_spectacular.utils import extend_schema_serializer


@extend_schema_serializer(component_name="StoreRequestSerializer")
class StorePostSerializer(serializers.Serializer):
    name = serializers.CharField(
        required=False,
        max_length=255,
    )

    url = serializers.URLField(
        required=True,
        max_length=2048,
    )

    azure_client_id = serializers.CharField(
        required=False,
        max_length=255,
    )

    azure_client_secret = serializers.CharField(
        required=False,
        max_length=255,
    )

    azure_tenant_id = serializers.CharField(
        required=False,
        max_length=255,
    )

    is_global = serializers.BooleanField(required=False)

    def validate(self, attrs):
        azure_values = [attrs.get(key) for key in ['azure_client_id', 'azure_client_secret', 'azure_tenant_id']]
        if any(azure_values) and not all(azure_values):
            raise serializers.ValidationError("All Azure fields must be provided")
        return attrs


@extend_schema_serializer(component_name="StorePatchSerializer")
class StorePatchSerializer(serializers.Serializer):
    url = serializers.URLField(
        required=False,
        max_length=2048,
    )

    azure_client_id = serializers.CharField(
        required=False,
        max_length=255,
    )

    azure_client_secret = serializers.CharField(
        required=False,
        max_length=255,
    )

    azure_tenant_id = serializers.CharField(
        required=False,
        max_length=255,
    )

    is_global = serializers.BooleanField(required=False)

    def validate(self, attrs):
        if not any(attrs.values()):
            raise serializers.ValidationError("At least one field must be provided")
        return attrs


@extend_schema_serializer(component_name="StoreResponseSerializer")
class StoreResponseSerializer(serializers.Serializer):
    name = serializers.CharField()
    url = serializers.URLField()
    azure_client_id = serializers.CharField()
    # Intentionally omit azure_client_secret
    azure_tenant_id = serializers.CharField()
    is_global = serializers.BooleanField()

@extend_schema_serializer(component_name="StoreListResponseSerializer")
class StoreListResponseSerializer(serializers.Serializer):
    stores = StoreResponseSerializer(many=True)
