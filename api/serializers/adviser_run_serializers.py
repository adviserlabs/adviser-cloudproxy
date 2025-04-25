from rest_framework import serializers

class AdviserRunSerializer(serializers.Serializer):
    cluster_id = serializers.CharField(required=False)
    cloud = serializers.CharField(required=False)
    region = serializers.CharField(required=False)
    instance_type = serializers.CharField(required=False)
    setup = serializers.CharField(required=False)
    run = serializers.CharField(required=True)
    work_dir = serializers.CharField(required=False)
    mount = serializers.CharField(required=False)
    zip_file = serializers.FileField(required=False)
    force_create = serializers.BooleanField(required=True)

    def validate_cloud(self, value):
        if value.lower() not in ["aws", "azure"]:
            raise serializers.ValidationError("Sorry, we only support AWS and Azure for now.")
        return value.lower()

    def validate(self, attrs):
        if attrs['force_create']:
            if "cloud" not in attrs or "region" not in attrs or "instance_type" not in attrs or "setup" not in attrs or "zip_file" not in attrs:
                raise serializers.ValidationError("Cloud, region, instance type, and setup are required when force_create is true.")
        
        if (not attrs['force_create']) and "cluster_id" not in attrs:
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
