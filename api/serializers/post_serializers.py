from rest_framework import serializers

class PostSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, required=True)
    content = serializers.CharField(required=True)
    tags = serializers.ListField(
        child=serializers.CharField(max_length=50),
        required=False,
        default=[]
    )

    def validate_title(self, value):
        """
        Custom validation for title field
        """
        if len(value.strip()) < 5:
            raise serializers.ValidationError("Title must be at least 5 characters long")
        return value

    def validate_content(self, value):
        """
        Custom validation for content field
        """
        if len(value.strip()) < 10:
            raise serializers.ValidationError("Content must be at least 10 characters long")
        return value 