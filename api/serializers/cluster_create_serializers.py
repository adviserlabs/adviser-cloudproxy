from rest_framework import serializers

class AWSCredentialsSerializer(serializers.Serializer):
    aws_access_key_id = serializers.CharField(required=True)
    aws_secret_access_key = serializers.CharField(required=True)
    aws_session_token = serializers.CharField(required=True)

class ClusterCreateSerializer(serializers.Serializer):
    cluster_name = serializers.CharField(required=True)
    cloud = serializers.CharField(required=True)
    region = serializers.CharField(required=True)
    instance_type = serializers.CharField(required=True)
    work_dir = serializers.CharField(required=True)
    setup = serializers.CharField(required=True)
    aws_credentials = AWSCredentialsSerializer(required=False)

    def validate_cloud(self, value):
        if value not in ["aws", "azure"]:
            raise serializers.ValidationError("Sorry, we only support AWS and Azure for now.")
        return value

    def validate(self, attrs):
        cloud = attrs.get("cloud")
        aws_credentials = attrs.get("aws_credentials")

        if cloud == "aws" and not aws_credentials:
            raise serializers.ValidationError({
                "aws_credentials": "This field is required when cloud is 'aws'."
            })
        if cloud != "aws" and aws_credentials:
            raise serializers.ValidationError({
                "aws_credentials": "This field should not be provided unless cloud is 'aws'."
            })
        return attrs
