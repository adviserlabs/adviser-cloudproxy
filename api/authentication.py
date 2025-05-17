import json
import requests
from jose import jwt
from django.conf import settings
from rest_framework import authentication, exceptions
from .utils.logger import LoggerSingleton

logger = LoggerSingleton.get_logger()

class JWTUser:
    def __init__(self, payload):
        self.payload = payload
        self.id = payload.get("sub")  # or any unique identifier
        self._is_authenticated = True

    @property
    def is_authenticated(self):
        return self._is_authenticated

class JWTAuthentication(authentication.BaseAuthentication):
    # List of paths that don't require authentication
    authentication_exempt_paths = [
        '/api/v1/login/',
        '/api/v1/refresh-token/',
        '/api/v1/revoke-refresh-token/',
        '/health/',
    ]

    def authenticate(self, request):
        # Skip authentication for exempt paths
        logger.debug(f"Request path: {request.path}")
        
        # Comprehensive path checking for exempt paths
        current_path = request.path
        
        # Check for login and token endpoints by path components
        if '/login/' in current_path or '/refresh-token/' in current_path or '/revoke-refresh-token/' in current_path or current_path == '/health/':
            logger.debug(f"Bypassing authentication for exempt path (component match): {current_path}")
            return None
            
        # Additionally check with endswith for more flexibility
        for exempt_path in self.authentication_exempt_paths:
            if current_path.endswith(exempt_path) or current_path == exempt_path:
                logger.debug(f"Bypassing authentication for exempt path: {current_path}")
                return None

        auth = request.headers.get('Authorization', None)
        
        if not auth:
            return None  # No token, skip authentication
        
        parts = auth.split()

        if len(parts) == 2:
            token = parts[1]
        else:
            raise exceptions.AuthenticationFailed('Authorization malformed')

        try:
            # Decode the JWT token
            payload, token = self.decode_jwt(token)
            # Attach the decoded payload as user (this is now `request.user`)
            user = JWTUser(payload)
            return (user, token)  # Return payload and token

        except Exception as e:
            raise exceptions.AuthenticationFailed(f'Unable to parse token: {str(e)}')

    def decode_jwt(self, token):
        try:
            # Fetch the public key from Auth0 to verify the JWT
            header = jwt.get_unverified_header(token)
            rsa_key = {}

            if 'kid' not in header:
                raise exceptions.AuthenticationFailed('Authorization malformed')

            # Get the key from Auth0 based on the 'kid'
            try:
                response = requests.get(f"{settings.AUTH0_ISSUER}/.well-known/jwks.json")
                jwks = response.json()

                for key in jwks['keys']:
                    if key['kid'] == header['kid']:
                        rsa_key = {
                            'kty': key['kty'],
                            'kid': key['kid'],
                            'use': key['use'],
                            'n': key['n'],
                            'e': key['e']
                        }

            except requests.exceptions.RequestException as e:
                raise exceptions.AuthenticationFailed('Unable to find appropriate key')

            if not rsa_key:
                raise exceptions.AuthenticationFailed('Unable to find appropriate key')

            # Strip any trailing slash from ISSUER_BASE_URL to match token's "iss"
            issuer = settings.AUTH0_ISSUER

            # Validate the JWT token using Auth0's public key
            payload = jwt.decode(
                token,
                rsa_key,
                algorithms=['RS256'],
                audience=settings.AUTH0_AUDIENCE,
                issuer=issuer  # Use the stripped version here
            )

            return (payload, token)  # return the decoded payload and the token itself

        except jwt.ExpiredSignatureError:
            raise exceptions.AuthenticationFailed('token is expired')
        except jwt.JWTClaimsError:
            raise exceptions.AuthenticationFailed('Incorrect claims, please check the audience and issuer')
        except Exception as e:
            raise exceptions.AuthenticationFailed(f'Unable to parse token: {str(e)}')
            
    # Methods for OpenAPI schema
    def authenticate_header(self, request):
        return 'Bearer'
