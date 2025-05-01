from rest_framework import serializers
from drf_spectacular.utils import extend_schema_serializer

@extend_schema_serializer(
    component_name="AdviserRunSerializer"
)
class AdviserRunSerializer(serializers.Serializer):
    """Serializer for running jobs on cloud clusters."""

    cluster_id = serializers.CharField(
        required=False,
        help_text="ID of the cluster to run the job on, if not given, a new cluster will be built"
    )

    run = serializers.CharField(
        required=True,
        help_text="Command to run on the cluster (e.g., python train.py)"
    )

    force_create = serializers.BooleanField(
            required=False,
            help_text="Create a new cluster for this Run, even if an existing cluster could perform the task"
    )

    cloud = serializers.CharField(
        required=False,
        help_text="Cloud provider (aws, azure, gcp)"
    )

    region = serializers.CharField(
        required=False,
        help_text="Cloud provider region (e.g., us-west-2, eastus)"
    )

    instance_type = serializers.CharField(
        required=False,
        help_text="Instance type for the cluster (e.g., p3.2xlarge)"
    )

    work_dir = serializers.CharField(
        required=False,
        help_text="Working directory path within the cluster"
    )

    mount = serializers.CharField(
        required=False,
        help_text="Path to mount data"
    )

    setup = serializers.CharField(
            required=False,
            help_text="Setup command(s) to initialise the cluster before running the Run Job"
    )

    clean = serializers.BooleanField(
            required=True,
            help_text="Clean up the cluster after the run is complete"
    )

    zip_file = serializers.FileField(
            required=False,
            help_text="Contains a ZIP file of the working directory including simulation code and data from user's local machine"
    )

    def validate_cloud(self, value):
        if value.lower() not in ["aws", "azure"]:
            raise serializers.ValidationError("Sorry, we only support AWS and Azure for now.")
        return value.lower()

    def validate(self, attrs):
        if attrs['force_create']:
            if "cloud" not in attrs or "region" not in attrs or "instance_type" not in attrs or "setup" not in attrs or "zip_file" not in attrs:
                raise serializers.ValidationError("Cloud, region, instance type, and setup are required when force_create is true.")
        
        if (not attrs['force_create']) and ("cluster_id" not in attrs or attrs['cluster_id'] == ""):
            raise serializers.ValidationError("Cluster ID is required when force_create is false.")
        if "work_dir" not in attrs:
            attrs['work_dir'] = ""
        if "mount" not in attrs:
            attrs['mount'] = ""
        if "bucket_name" not in attrs:
            attrs['bucket_name'] = ""
        if "setup" not in attrs:
            attrs['setup'] = ""
        return attrs
    def validate_zip_file(self, value):
        if value is not None and not value.name.endswith('.zip'):
            raise serializers.ValidationError("Only .zip files are allowed.")
        return value
