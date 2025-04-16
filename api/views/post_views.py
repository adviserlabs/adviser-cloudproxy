from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from ..serializers import PostSerializer

class PostListView(APIView):
    permission_classes = [IsAuthenticated]  # ✅ Enforce Auth

    def get(self, request):
        return Response({"message": "List of posts"})

    def post(self, request):
        serializer = PostSerializer(data=request.data)
        if serializer.is_valid():
            # If the data is valid, you can access the validated data
            validated_data = serializer.validated_data
            user_id = request.user.id
            
            # Here you would typically save the data to your database
            # For example:
            # post = Post.objects.create(
            #     title=validated_data['title'],
            #     content=validated_data['content'],
            #     tags=validated_data['tags'],
            #     user_id=user_id
            # )
            
            return Response({
                "message": "Post created successfully",
                "data": validated_data,
                "user_id": user_id
            }, status=status.HTTP_201_CREATED)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
