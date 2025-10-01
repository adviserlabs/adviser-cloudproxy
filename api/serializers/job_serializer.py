from rest_framework import serializers

class JobSerializer(serializers.Serializer):
    """Serializer for job data"""
    id = serializers.IntegerField(read_only=True)
    user_id = serializers.CharField(read_only=True)
    status = serializers.CharField(read_only=True)
    work_dir = serializers.CharField()
    run = serializers.CharField()
    setup = serializers.CharField(required=False, allow_null=True)
    mount = serializers.CharField(required=False, allow_null=True)
    cloud = serializers.CharField(required=False, default="aws")
    created_at = serializers.DateTimeField(read_only=True)
    completed_at = serializers.DateTimeField(read_only=True, required=False, allow_null=True)
    azure_storage_account = serializers.CharField(required=False, allow_null=True)
    azure_storage_resource_group = serializers.CharField(required=False, allow_null=True)
    cluster_id = serializers.IntegerField()
    bucket_name = serializers.CharField(required=False, allow_null=True)
    region = serializers.CharField(read_only=True, required=False, allow_null=True)
    cluster_name = serializers.CharField(read_only=True, required=False, allow_null=True)
    container_image_uri = serializers.CharField(required=False, allow_null=True)

class JobCreateRequestSerializer(serializers.Serializer):
    """Serializer for job creation request"""
    run = serializers.CharField()
    workDir = serializers.CharField()
    setup = serializers.CharField(required=False, allow_null=True)
    mount = serializers.CharField(required=False, allow_null=True)
    cloud = serializers.CharField(required=False, default="aws")
    clusterId = serializers.IntegerField()
    container_image_uri = serializers.CharField(required=False, allow_null=True, help_text="Container image URI (e.g., 'docker.io/ubuntu:22.04'). If provided, job will run in a container.")
    registry_username = serializers.CharField(required=False, allow_null=True, help_text="Docker registry username for private registries")
    registry_password = serializers.CharField(required=False, allow_null=True, help_text="Docker registry password for private registries")

class JobCreateResponseSerializer(serializers.Serializer):
    """Serializer for job creation response"""
    message = serializers.CharField()
    job = JobSerializer()

class JobStatusUpdateSerializer(serializers.Serializer):
    """Serializer for job status update request"""
    VALID_STATUSES = ['PENDING', 'RUNNING', 'SUCCESS', 'FAIL']
    status = serializers.ChoiceField(choices=VALID_STATUSES)

class JobStatusUpdateResponseSerializer(serializers.Serializer):
    """Serializer for job status update response"""
    message = serializers.CharField()

class JobBucketUpdateSerializer(serializers.Serializer):
    """Serializer for job bucket update request"""
    bucketName = serializers.CharField()

class JobBucketUpdateResponseSerializer(serializers.Serializer):
    """Serializer for job bucket update response"""
    message = serializers.CharField()

class JobAzureStorageUpdateSerializer(serializers.Serializer):
    """Serializer for job Azure storage update request"""
    azureStorageAccount = serializers.CharField()
    azureStorageResourceGroup = serializers.CharField()

class JobAzureStorageUpdateResponseSerializer(serializers.Serializer):
    """Serializer for job Azure storage update response"""
    message = serializers.CharField()