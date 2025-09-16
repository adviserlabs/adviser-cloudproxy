from rest_framework import serializers
from drf_spectacular.utils import extend_schema_serializer


@extend_schema_serializer(component_name="StoreRequestSerializer")
class StoreRequestSerializer(serializers.Serializer):
    name = serializers.CharField(
        required=True,
        max_length=255,
    )
    url = serializers.URLField(
        required=True,
        max_length=2048,
    )

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Name cannot be empty or whitespace only")
        return value.strip()


@extend_schema_serializer(component_name="StoreResponseSerializer")
class StoreResponseSerializer(serializers.Serializer):
    name = serializers.CharField()
    url = serializers.URLField()
