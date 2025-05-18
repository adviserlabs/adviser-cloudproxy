from drf_spectacular.extensions import OpenApiAuthenticationExtension
from api.authentication import JWTAuthentication

class JWTAuthenticationScheme(OpenApiAuthenticationExtension):
    """OpenAPI schema extension for JWT Authentication"""
    target_class = JWTAuthentication
    name = 'JWTAuth'  # name used in the schema

    def get_security_definition(self, auto_schema):
        return {
            'type': 'http',
            'scheme': 'bearer',
            'bearerFormat': 'JWT',
            'description': 'Enter your JWT token in the format: Bearer <token>'
        }