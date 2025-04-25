from rest_framework import serializers

class ClusterCreateSerializer(serializers.Serializer):
    cloud = serializers.CharField(required=True)
    region = serializers.CharField(required=True)
    instance_type = serializers.CharField(required=True)
    work_dir = serializers.CharField(required=False)
    setup = serializers.CharField(required=True)
    zip_file = serializers.FileField(required=True)

    def validate_cloud(self, value):
        if value.lower() not in ["aws", "azure"]:
            raise serializers.ValidationError("Sorry, we only support AWS and Azure for now.")
        return value.lower()

    def validate_zip_file(self, value):
        if not value.name.endswith('.zip'):
            raise serializers.ValidationError("Only .zip files are allowed.")
        return value
