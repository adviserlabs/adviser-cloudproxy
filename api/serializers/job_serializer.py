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

class JobCreateRequestSerializer(serializers.Serializer):
    """Serializer for job creation request"""
    run = serializers.CharField()
    workDir = serializers.CharField()
    setup = serializers.CharField(required=False, allow_null=True)
    mount = serializers.CharField(required=False, allow_null=True)
    cloud = serializers.CharField(required=False, default="aws")
    clusterId = serializers.IntegerField()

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