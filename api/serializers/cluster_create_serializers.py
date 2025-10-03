from drf_spectacular.utils import extend_schema_serializer
from rest_framework import serializers

from api.utils.constants import AWS_REGIONS, AZURE_REGIONS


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

    workdir = serializers.CharField(
        required=False,
        help_text="Working directory path within the cluster"
    )

    work_dir = serializers.CharField( # DEPRECATED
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

    num_nodes = serializers.IntegerField(
        required=False,
        default=1,
        help_text="Number of instances to launch in the cluster (default: 1)"
    )

    disk_size = serializers.IntegerField(
        required=False,
        help_text="Disk size in GiB for each instance in the cluster"
    )

    storage_size_gib = serializers.IntegerField( # DEPRECATED
        required=False,
        help_text="Disk size in GiB for each instance in the cluster"
    )

    image_id = serializers.CharField(
        required=False,
        help_text="Custom AMI ID for ARM64 instances (e.g., ami-12345678). If not specified, Skypilot will auto-select x86_64 AMI."
    )

    nodeos_image_id = serializers.CharField( # DEPRECATED
        required=False,
        help_text="Custom AMI ID for ARM64 instances (e.g., ami-12345678). If not specified, Skypilot will auto-select x86_64 AMI."
    )

    short_name = serializers.CharField(
        required=False,
        max_length=24,
        help_text="Short name for the cluster (max 24 UTF-8 characters). If not provided, a semi-random name will be generated."
    )

    stores = serializers.CharField(
        required=False,
        help_text="A list of Adviser Store names, S3 URLs, and Azure Blob Storage URLs"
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

    def validate_num_nodes(self, value):
        if value <= 0:
            raise serializers.ValidationError("Number of nodes must be a positive integer.")
        return value

    def validate_disk_size(self, value):
        """Validate that the disk size is a positive integer."""
        if value is not None and value <= 0:
            raise serializers.ValidationError("Disk size must be a positive integer (in GiB).")
        return value

    def validate_storage_size_gib(self, value): # DEPRECATED
        """Validate that the storage size is a positive integer."""
        if value is not None and value <= 0:
            raise serializers.ValidationError("Storage size must be a positive integer (in GiB).")
        return value

    def validate_short_name(self, value):
        """Validate that the short_name is within 24 UTF-8 characters."""
        if value is not None:
            if len(value.encode('utf-8')) > 24:
                raise serializers.ValidationError("Short name must be within 24 UTF-8 characters.")
            if len(value.strip()) == 0:
                raise serializers.ValidationError("Short name cannot be empty.")
        return value

    def validate(self, attrs):
        if (attrs["cloud"] == "aws"):
            if (attrs["region"] not in AWS_REGIONS):
                raise serializers.ValidationError(f"Invalid AWS region: {attrs['region']}. Valid regions are: {', '.join(AWS_REGIONS)}")
        elif (attrs["cloud"] == "azure"):
            if (attrs["region"] not in AZURE_REGIONS):
                raise serializers.ValidationError(f"Invalid Azure region: {attrs['region']}. Valid regions are: {', '.join(AZURE_REGIONS)}")
        return attrs
