from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from drf_spectacular.utils import extend_schema, OpenApiResponse
from django.db import IntegrityError

from ..models import Store
from ..serializers.store_serializer import StorePostSerializer, StoreResponseSerializer, StorePatchSerializer, StoreListResponseSerializer
from ..utils import get_org_id_from_request
from ..utils.logger import get_structured_logger

logger = get_structured_logger()


class StoreView(APIView):
    """Store cloud storage URLs, such as AWS S3 or Azure Blob Storage."""
    permission_classes = [IsAuthenticated]

    @extend_schema(
        description="List all stores in the organization.",
        responses={
            200: StoreListResponseSerializer,
            500: OpenApiResponse(description="Internal server error"),
        }
    )
    def get(self, request):
        """List all stores in the organization."""
        try:
            # Get organization ID from request
            org_id = get_org_id_from_request(request)

            # Get all stores for this organization
            stores = Store.objects.filter(org_id=org_id).order_by('name')

            # Serialize the stores
            store_data = [{'name': store.name, 'url': store.url} for store in stores]

            logger.info("Stores listed",
                       store_count=len(store_data),
                       org_id=org_id,
                       method="GET",
                       endpoint="/api/v1/store")

            response_data = {'stores': store_data}
            response_serializer = StoreListResponseSerializer(response_data)

            return Response(response_serializer.data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error("Error in store GET endpoint",
                        error=str(e),
                        method="GET",
                        endpoint="/api/v1/store")
            return Response(
                {'error': f'Internal server error: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @extend_schema(
        description="Store cloud storage URLs, such as AWS S3 or Azure Blob Storage.",
        request=StorePostSerializer,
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
            serializer = StorePostSerializer(data=request.data)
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

    @extend_schema(
        description="Update a store's URL by name.",
        request=StorePatchSerializer,
        responses={
            200: StoreResponseSerializer,
            400: OpenApiResponse(description="Bad request"),
            404: OpenApiResponse(description="Store not found"),
            500: OpenApiResponse(description="Internal server error"),
        }
    )
    def patch(self, request):
        """Update a store's URL by name."""
        try:
            # Get name from query parameter
            store_name = request.query_params.get('name')
            if not store_name:
                return Response(
                    {'error': 'Name query parameter is required.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            serializer = StorePatchSerializer(data=request.data)
            if not serializer.is_valid():
                return Response(
                    serializer.errors,
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Get organization ID from request
            org_id = get_org_id_from_request(request)

            # Find the store by name and org_id
            try:
                store = Store.objects.get(name=store_name, org_id=org_id)
            except Store.DoesNotExist:
                return Response(
                    {'error': f'Store with name "{store_name}" not found.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Update the URL
            store.url = serializer.validated_data['url']
            store.save()

            logger.info("Store URL updated",
                       name=store.name,
                       url=store.url,
                       org_id=store.org_id,
                       method="PATCH",
                       endpoint="/api/v1/store")

            response_data = {
                'name': store.name,
                'url': store.url
            }

            response_serializer = StoreResponseSerializer(response_data)
            return Response(response_serializer.data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error("Error in store PATCH endpoint",
                        error=str(e),
                        method="PATCH",
                        endpoint="/api/v1/store")
            return Response(
                {'error': f'Internal server error: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @extend_schema(
        description="Delete a store by name.",
        responses={
            204: OpenApiResponse(description="Store deleted successfully"),
            400: OpenApiResponse(description="Bad request"),
            404: OpenApiResponse(description="Store not found"),
            500: OpenApiResponse(description="Internal server error"),
        }
    )
    def delete(self, request):
        """Delete a store by name."""
        try:
            # Get name from query parameter
            store_name = request.query_params.get('name')
            if not store_name:
                return Response(
                    {'error': 'Name query parameter is required.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Get organization ID from request
            org_id = get_org_id_from_request(request)

            # Find the store by name and org_id
            try:
                store = Store.objects.get(name=store_name, org_id=org_id)
            except Store.DoesNotExist:
                return Response(
                    {'error': f'Store with name "{store_name}" not found.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Delete the store
            store.delete()

            logger.info("Store deleted",
                       name=store_name,
                       org_id=org_id,
                       method="DELETE",
                       endpoint="/api/v1/store")

            return Response(status=status.HTTP_204_NO_CONTENT)

        except Exception as e:
            logger.error("Error in store DELETE endpoint",
                        error=str(e),
                        method="DELETE",
                        endpoint="/api/v1/store")
            return Response(
                {'error': f'Internal server error: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
