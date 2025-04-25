from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field, extend_schema_serializer

@extend_schema_serializer(
    component_name="ClusterCreateSerializer"
)
class ClusterCreateSerializer(serializers.Serializer):
    """Serializer for creating a new cloud cluster."""

    cloud = serializers.CharField(
        required=True,
        help_text="Cloud provider (aws, azure)"
    )

    region = serializers.CharField(
        required=True,
        help_text="Cloud provider region (e.g., us-west-2, eastus)"
    )

    instance_type = serializers.CharField(
        required=True,
        help_text="Instance type for the cluster (e.g., p3.2xlarge)"
    )

    work_dir = serializers.CharField(
        required=False,
        help_text="Working directory path within the cluster"
    )

    setup = serializers.CharField(
        required=True,
        help_text="Commands to run for cluster setup (e.g., pip install -r requirements.txt)"
    )

    zip_file = serializers.FileField(
        required=True,
        help_text="ZIP file containing the necessary files for the cluster"
    )

    def validate_cloud(self, value):
        """Validate the cloud provider."""
        if value.lower() not in ["aws", "azure"]:
            raise serializers.ValidationError("Sorry, we only support AWS and Azure for now.")
        return value.lower()

    def validate_zip_file(self, value):
        """Validate that the uploaded file is a ZIP file."""
        if not value.name.endswith('.zip'):
            raise serializers.ValidationError("Only .zip files are allowed.")
        return value
