from api.models import Store
from api.serializers.store_serializer import StorePostSerializer, StoreResponseSerializer, StorePatchSerializer, StoreListResponseSerializer
from api.utils import get_org_id_from_request
from api.utils.logger import get_structured_logger
from api.utils.secret_utils import aws_secret_access_key_key, azure_client_secret_key, delete_secret, get_secret, put_secret
from django.db import IntegrityError
from drf_spectacular.utils import extend_schema, OpenApiResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView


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

            logger.info("Stores listed",
                       store_count=len(stores),
                       org_id=org_id,
                       method="GET",
                       endpoint="/api/v1/store")

            # Serialize the stores
            stores = [vars(store) for store in stores]
            for i in range(len(stores)):
                del stores[i]['org_id']
            response_data = {'stores': stores}

            response_serializer = StoreListResponseSerializer(response_data)
            return Response(response_serializer.data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error("Error in store GET endpoint",
                        error=str(e),
                        method="GET",
                        endpoint="/api/v1/store")
            return Response(
                {'error': 'Internal server error'},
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

            # If name is not provided, use the container name
            name = serializer.validated_data.get('name', serializer.validated_data['url'].split('/')[-1])

            store = None
            try:
                org_id = get_org_id_from_request(request)
                store = Store.objects.create(
                    name=name,
                    url=serializer.validated_data['url'],
                    org_id=org_id,
                    aws_access_key_id=serializer.validated_data.get('aws_access_key_id', None),
                    azure_client_id=serializer.validated_data.get('azure_client_id', None),
                    azure_tenant_id=serializer.validated_data.get('azure_tenant_id', None),
                    is_global=serializer.validated_data.get('is_global', False),
                )
            except IntegrityError:
                return Response(
                    {"error": f"Store {name} already exists."},
                    status=status.HTTP_409_CONFLICT
                )

            aws_secret_access_key = serializer.validated_data.get('aws_secret_access_key', None)
            if aws_secret_access_key:
                put_secret(aws_secret_access_key_key(org_id, name), aws_secret_access_key)

            azure_client_secret = serializer.validated_data.get('azure_client_secret', None)
            if azure_client_secret:
                put_secret(azure_client_secret_key(org_id, name), azure_client_secret)

            logger.info("Store created",
                       name=store.name,
                       url=store.url,
                       org_id=store.org_id,
                       aws_access_key_id=serializer.validated_data.get('aws_access_key_id', None),
                       aws_secret_access_key="*" * 8 if aws_secret_access_key else None,
                       azure_client_id=store.azure_client_id,
                       azure_client_secret="*" * 8 if azure_client_secret else None,
                       azure_tenant_id=store.azure_tenant_id,
                       method="POST",
                       endpoint="/api/v1/store")

            response_data = vars(store)
            del response_data['org_id']

            response_serializer = StoreResponseSerializer(response_data)
            return Response(response_serializer.data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error("Error in store endpoint",
                        error=str(e),
                        method="POST",
                        endpoint="/api/v1/store")
            return Response(
                {"error": "Internal server error"},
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
            name = request.query_params.get('name')
            if not name:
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
                store = Store.objects.get(name=name, org_id=org_id)
            except Store.DoesNotExist:
                return Response(
                    {'error': f'Store with name "{name}" not found.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            store.url = serializer.validated_data.get('url', store.url)
            store.aws_access_key_id = serializer.validated_data.get('aws_access_key_id', store.aws_access_key_id)
            store.azure_client_id = serializer.validated_data.get('azure_client_id', store.azure_client_id)
            store.azure_tenant_id = serializer.validated_data.get('azure_tenant_id', store.azure_tenant_id)
            store.is_global = serializer.validated_data.get('is_global', store.is_global)

            try:
                aws_secret_access_key = get_secret(aws_secret_access_key_key(org_id, store.name))
            except Exception:
                aws_secret_access_key = None

            try:
                azure_client_secret = get_secret(azure_client_secret_key(org_id, store.name))
            except Exception:
                azure_client_secret = None

            aws_secret_access_key = serializer.validated_data.get('aws_secret_access_key', aws_secret_access_key)
            azure_client_secret = serializer.validated_data.get('azure_client_secret', azure_client_secret)

            aws_values = [store.aws_access_key_id, aws_secret_access_key]
            if any(aws_values) and not all(aws_values):
                    return Response(
                        {'error': 'All AWS fields must be provided.'},
                        status=status.HTTP_400_BAD_REQUEST
                    )

            az_values = [store.azure_client_id, store.azure_tenant_id, azure_client_secret]
            if any(az_values) and not all(az_values):
                    return Response(
                        {'error': 'All Azure fields must be provided.'},
                        status=status.HTTP_400_BAD_REQUEST
                    )

            store.save()

            if aws_secret_access_key:
                put_secret(aws_secret_access_key_key(org_id, name), aws_secret_access_key)

            if azure_client_secret:
                put_secret(azure_client_secret_key(org_id, name), azure_client_secret)

            logger.info("Store updated",
                       name=store.name,
                       url=store.url,
                       org_id=store.org_id,
                       aws_access_key_id=store.aws_access_key_id,
                       aws_secret_access_key="*" * 8 if aws_secret_access_key else None,
                       azure_client_id=store.azure_client_id,
                       azure_client_secret="*" * 8 if azure_client_secret else None,
                       azure_tenant_id=store.azure_tenant_id,
                       is_global=store.is_global,
                       method="PATCH",
                       endpoint="/api/v1/store")

            response_data = vars(store)
            del response_data['org_id']

            response_serializer = StoreResponseSerializer(response_data)
            return Response(response_serializer.data, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error("Error in store PATCH endpoint",
                        error=str(e),
                        method="PATCH",
                        endpoint="/api/v1/store")
            return Response(
                {"error": "Internal server error"},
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
            name = request.query_params.get('name')
            if not name:
                return Response(
                    {'error': 'Name query parameter is required.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Get organization ID from request
            org_id = get_org_id_from_request(request)

            # Find the store by name and org_id
            try:
                store = Store.objects.get(name=name, org_id=org_id)
            except Store.DoesNotExist:
                return Response(
                    {'error': f'Store with name "{name}" not found.'},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Delete the store
            store.delete()

            delete_secret(aws_secret_access_key_key(org_id, name))
            delete_secret(azure_client_secret_key(org_id, name))

            logger.info("Store deleted",
                       name=name,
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
                {'error': 'Internal server error'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
