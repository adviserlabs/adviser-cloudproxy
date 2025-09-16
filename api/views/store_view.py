from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from drf_spectacular.utils import extend_schema, OpenApiResponse
from django.db import IntegrityError

from ..models import Store
from ..serializers.store_serializer import StoreRequestSerializer, StoreResponseSerializer
from ..utils import get_org_id_from_request
from ..utils.logger import get_structured_logger

logger = get_structured_logger()


class StoreView(APIView):
    """Store cloud storage URLs, such as AWS S3 or Azure Blob Storage."""
    permission_classes = [IsAuthenticated]

    @extend_schema(
        description="Store cloud storage URLs, such as AWS S3 or Azure Blob Storage.",
        request=StoreRequestSerializer,
        responses={
            200: StoreResponseSerializer,
            400: OpenApiResponse(description="Bad request"),
            409: OpenApiResponse(description="Conflict"),
            500: OpenApiResponse(description="Internal server error"),
        }
    )

    def post(self, request):
        """Store a name and URL pair."""
        try:
            serializer = StoreRequestSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(
                    serializer.errors,
                    status=status.HTTP_400_BAD_REQUEST
                )

            store = None
            try:
                store = Store.objects.create(
                    name=serializer.validated_data['name'],
                    url=serializer.validated_data['url'],
                    org_id=get_org_id_from_request(request)
                )
            except IntegrityError:
                return Response(
                    {'error': 'A store already exists with this name.'},
                    status=status.HTTP_409_CONFLICT
                )

            logger.info("",
                       name=store.name,
                       url=store.url,
                       org_id=store.org_id,
                       method="POST",
                       endpoint="/api/v1/store")

            response_data = {
                'name': store.name,
                'url': store.url
            }

            response_serializer = StoreResponseSerializer(response_data)

            return Response(response_serializer.data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error("Error in store endpoint",
                        error=str(e),
                        method="POST",
                        endpoint="/api/v1/store")
            return Response(
                {'error': f'Internal server error: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
