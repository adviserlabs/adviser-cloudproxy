from rest_framework import serializers
from drf_spectacular.utils import extend_schema_serializer

@extend_schema_serializer(
    component_name="ClusterDeleteSerializer"
)
class ClusterDeleteSerializer(serializers.Serializer):
    """
    Serializer for deleting cloud clusters.

    This serializer has no fields as the cluster ID is provided in the URL.
    """
    pass
