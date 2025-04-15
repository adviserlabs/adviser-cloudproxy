from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

class PostListView(APIView):
    permission_classes = [IsAuthenticated]  # ✅ Enforce Auth

    def get(self, request):
        return Response({"message": "List of posts"})

    def post(self, request):
        data = request.data
        user_id = request.user.id
        return Response({
            "message": "Post created",
            "data": data,
            "user_id": user_id
        })
