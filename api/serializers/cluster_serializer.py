from rest_framework import serializers

class ClusterSerializer(serializers.Serializer):
    """Serializer for cluster data"""
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(required=False)
    cloud = serializers.CharField()
    org_id = serializers.IntegerField(read_only=True)
    status = serializers.CharField(required=False)
    work_dir = serializers.CharField()
    setup = serializers.CharField(required=False, allow_null=True)
    user_id = serializers.CharField(read_only=True)
    instance_type = serializers.CharField()
    region = serializers.CharField()
    num_nodes = serializers.IntegerField(required=False, default=1)
    nodeos_image_id = serializers.CharField(required=False, allow_null=True)
    short_name = serializers.CharField(required=False, allow_null=True, max_length=24)
    created_at = serializers.DateTimeField(read_only=True)
    deleted_at = serializers.DateTimeField(read_only=True, allow_null=True)

class ClusterCreateRequestSerializer(serializers.Serializer):
    """Serializer for cluster creation request"""
    cloud = serializers.CharField()
    instanceType = serializers.CharField()
    region = serializers.CharField()
    setup = serializers.CharField(required=False, allow_null=True)
    workDir = serializers.CharField()
    status = serializers.CharField(required=False)
    instanceCount = serializers.IntegerField(required=False, default=1)

class ClusterCreateResponseSerializer(serializers.Serializer):
    """Serializer for cluster creation response"""
    cluster = ClusterSerializer()
    message = serializers.CharField(required=False)

class ClusterStatusUpdateSerializer(serializers.Serializer):
    """Serializer for cluster status update request"""
    status = serializers.CharField()

class ClusterStatusUpdateResponseSerializer(serializers.Serializer):
    """Serializer for cluster status update response"""
    message = serializers.CharField()
