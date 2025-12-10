from rest_framework import serializers
from drf_spectacular.utils import extend_schema_serializer

@extend_schema_serializer(
    component_name="AdviserRunSerializer"
)
class AdviserRunSerializer(serializers.Serializer):
    """Serializer for running jobs on cloud clusters."""

    cluster_id = serializers.CharField(
        required=False,
        help_text="ID of the cluster to run the job on. If not provided, will try to use an available cluster or create a new one."
    )

    run = serializers.CharField(
        required=True,
        help_text="Command to run on the cluster (e.g., python train.py)"
    )

    cloud = serializers.CharField(
        required=False,
        help_text="Cloud provider (aws, azure, gcp). Required when no cluster_id is provided."
    )

    region = serializers.CharField(
        required=False,
        help_text="Cloud provider region (e.g., us-west-2, eastus). Required when no cluster_id is provided."
    )

    instance_type = serializers.CharField(
        required=False,
        help_text="Instance type for the cluster (e.g., p3.2xlarge). Required when no cluster_id is provided."
    )

    work_dir = serializers.CharField( # DEPRECATED
        required=False,
        help_text="Working directory path within the cluster"
    )

    mount = serializers.CharField( # DEPRECATED
        required=False,
        help_text="Path to mount data"
    )

    setup = serializers.CharField(
        required=False,
        help_text="Setup command(s) to initialize the cluster before running the Run Job"
    )

    zip_file = serializers.FileField(
        required=False,
        help_text="Contains a ZIP file of the working directory including simulation code and data from user's local machine. Required when creating new clusters."
    )

    nodeos_image_id = serializers.CharField(
        required=False,
        help_text="Custom AMI ID for ARM64 instances (e.g., ami-12345678). If not specified, Skypilot will auto-select x86_64 AMI. Only used when creating new clusters."
    )

    stores = serializers.CharField(
        required=False,
        help_text="A comma-delimited list of Adviser Store names, S3 URLs, and Azure Blob Storage URLs"
    )

    num_nodes = serializers.IntegerField(
        required=False,
        default=1,
        help_text="Number of instances to launch in the cluster (default: 1)"
    )

    container_image_uri = serializers.CharField(
        required=False,
        help_text="Container image URI (e.g., 'docker.io/ubuntu:22.04'). If provided, job will run in a container."
    )

    registry_username = serializers.CharField(
        required=False,
        help_text="Docker registry username for private registries"
    )

    registry_password = serializers.CharField(
        required=False,
        help_text="Docker registry password for private registries"
    )

    def validate_cloud(self, value):
        if value.lower() not in ["aws", "azure"]:
            raise serializers.ValidationError("Sorry, we only support AWS and Azure for now.")
        return value.lower()

    def validate(self, attrs):
        # Set defaults for optional fields
        if "work_dir" not in attrs:
            attrs['work_dir'] = ""
        if "mount" not in attrs:
            attrs['mount'] = ""

        # If no cluster_id is provided, cloud, region, and instance_type are required
        if not attrs.get('cluster_id'):
            required_fields = ['cloud', 'region', 'instance_type']
            missing_fields = [field for field in required_fields if not attrs.get(field)]
            if missing_fields:
                raise serializers.ValidationError(
                    f"When no cluster_id is provided, these fields are required: {', '.join(missing_fields)}"
                )

        container_image_uri = attrs.get('container_image_uri')
        registry_params = [container_image_uri, attrs.get('registry_username'), attrs.get('registry_password')]
        if not (registry_params == [container_image_uri, None, None] or all(registry_params)):
            raise serializers.ValidationError("Must pass a container URI or all three registry parameters")

        return attrs

    def validate_zip_file(self, value):
        if value is not None and not value.name.endswith('.zip'):
            raise serializers.ValidationError("Only .zip files are allowed.")
        return value
