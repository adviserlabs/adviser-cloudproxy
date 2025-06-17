from rest_framework import serializers

class CliCheckRequestSerializer(serializers.Serializer):
    """Serializer for CLI check request"""
    build_date = serializers.CharField(
        help_text="Build timestamp in ISO format (e.g., 2025-06-13T22:19:30.382Z)"
    )

class CliCheckResponseSerializer(serializers.Serializer):
    """Serializer for CLI check response"""
    status = serializers.ChoiceField(
        choices=['upToDate', 'outOfDate'],
        help_text="Whether the CLI build is up to date"
    )