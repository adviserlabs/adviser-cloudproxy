from rest_framework import serializers

class ClusterCreateSerializer(serializers.Serializer):
    cluster_id = serializers.CharField(required=True)
    cluster_name = serializers.CharField(required=True)
    cloud = serializers.CharField(required=True)
    region = serializers.CharField(required=True)
    instance_type = serializers.CharField(required=True)
    work_dir = serializers.CharField(required=False)
    setup = serializers.CharField(required=True)
    aws_access_key_id = serializers.CharField(required=False)
    aws_secret_access_key = serializers.CharField(required=False)
    aws_session_token = serializers.CharField(required=False)
    zip_file = serializers.FileField(required=True)

    def validate_cloud(self, value):
        if value.lower() not in ["aws", "azure"]:
            raise serializers.ValidationError("Sorry, we only support AWS and Azure for now.")
        return value.lower()

    def validate_zip_file(self, value):
        if not value.name.endswith('.zip'):
            raise serializers.ValidationError("Only .zip files are allowed.")
        return value

    def validate(self, attrs):
        cloud = attrs.get("cloud")
        aws_access_key_id = attrs.get("aws_access_key_id")
        aws_secret_access_key = attrs.get("aws_secret_access_key")
        aws_session_token = attrs.get("aws_session_token")

        if cloud == "aws":
            if not all([aws_access_key_id, aws_secret_access_key, aws_session_token]):
                raise serializers.ValidationError("AWS credentials are required when cloud is 'aws'.")
            # Convert to the expected format
            attrs["aws_credentials"] = {
                "aws_access_key_id": aws_access_key_id,
                "aws_secret_access_key": aws_secret_access_key,
                "aws_session_token": aws_session_token
            }
        elif any([aws_access_key_id, aws_secret_access_key, aws_session_token]):
            raise serializers.ValidationError("AWS credentials should not be provided unless cloud is 'aws'.")
        
        return attrs
