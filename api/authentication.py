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
        
class JWTToken:
    def __init__(self, token, payload):
        self.token = token
        self.payload = payload
        
    def __str__(self):
        return self.token

class JWTAuthentication(authentication.BaseAuthentication):
    # List of paths that don't require authentication
    authentication_exempt_paths = [
        '/api/v1/login/',
        '/api/v1/refresh-token/',
        '/api/v1/revoke-refresh-token/',
        '/api/v1/signup/',
        '/health/',
        '/api/schema/',
        '/api/docs/',
        '/api/redoc/',
        # '/api/v1/users/clusters/',  # No longer exempt
    ]

    def authenticate(self, request):
        # Enhanced debug logging for authentication
        logger.debug(f"Request path: {request.path}")
        logger.debug(f"Request method: {request.method}")
        logger.debug(f"Request headers: {dict(request.headers)}")
        
        # Comprehensive path checking for exempt paths
        current_path = request.path
        
        # Check for login, token, signup, and API docs endpoints by path components
        if '/login/' in current_path \
                or '/refresh-token/' in current_path \
                or '/revoke-refresh-token/' in current_path \
                or '/signup/' in current_path \
                or current_path == '/health/' \
                or '/api/schema/' in current_path \
                or '/api/docs/' in current_path \
                or '/api/redoc/' in current_path:
            logger.debug(f"Bypassing authentication for exempt path (component match): {current_path}")
            return None
            
        # Additionally check with endswith for more flexibility
        for exempt_path in self.authentication_exempt_paths:
            if current_path.endswith(exempt_path) or current_path == exempt_path:
                logger.debug(f"Bypassing authentication for exempt path: {current_path}")
                return None

        auth = request.headers.get('Authorization', None)
        logger.debug(f"Authorization header: {auth if auth else 'None'}")
        
        if not auth:
            logger.warning(f"No Authorization header found for {request.path}")
            raise exceptions.AuthenticationFailed('Authentication credentials were not provided')

        try:
            parts = auth.split()
            if len(parts) == 2:
                token = parts[1]
            else:
                raise exceptions.AuthenticationFailed('Authorization malformed')
        except:
            logger.debug(f"Could not split auth={auth}")
            raise exceptions.AuthenticationFailed('Authorization malformed')

        try:
            # Decode the JWT token
            payload, raw_token = self.decode_jwt(token)
            # Attach the decoded payload as user (this is now `request.user`)
            user = JWTUser(payload)
            # Create a token object with both token and payload (this is now `request.auth`)
            auth_token = JWTToken(raw_token, payload)

            logger.debug(f"Returning user/auth_token")
            return (user, auth_token)  # Return user and token object
        except Exception as e:
            logger.error(f"Authentication failure for {request.path}: {str(e)}")
            logger.error(f"Headers: {dict(request.headers)}")
            raise exceptions.AuthenticationFailed(f'Unable to parse token: {str(e)}')

    def decode_jwt(self, token):
        try:
            # Fetch the public key from Auth0 to verify the JWT
            header = jwt.get_unverified_header(token)
            logger.debug(f"Token header: {header}")
            rsa_key = {}

            if 'kid' not in header:
                logger.error("Token header missing 'kid' field")
                raise exceptions.AuthenticationFailed('Authorization malformed')

            # Get the key from Auth0 based on the 'kid'
            try:
                jwks_url = f"{settings.AUTH0_ISSUER}/.well-known/jwks.json"
                logger.debug(f"Fetching JWKS from: {jwks_url}")
                response = requests.get(jwks_url)
                jwks = response.json()
                logger.debug(f"JWKS response status: {response.status_code}")

                for key in jwks['keys']:
                    if key['kid'] == header['kid']:
                        rsa_key = {
                            'kty': key['kty'],
                            'kid': key['kid'],
                            'use': key['use'],
                            'n': key['n'],
                            'e': key['e']
                        }
                        logger.debug(f"Found matching key with kid: {key['kid']}")

            except requests.exceptions.RequestException as e:
                logger.error(f"Failed to fetch JWKS: {str(e)}")
                raise exceptions.AuthenticationFailed('Unable to find appropriate key')

            if not rsa_key:
                logger.error(f"No matching key found for kid: {header.get('kid')}")
                raise exceptions.AuthenticationFailed('Unable to find appropriate key')

            # Get unverified payload to check what claims are in the token
            try:
                unverified_payload = jwt.get_unverified_claims(token)
                #logger.debug(f"Unverified token claims: {unverified_payload}")
                #logger.debug(f"Token 'aud' claim: {unverified_payload.get('aud')}")
                #logger.debug(f"Expected audience: {settings.AUTH0_AUDIENCE}")
                #logger.debug(f"Token 'iss' claim: {unverified_payload.get('iss')}")
            except Exception as e:
                logger.error(f"Failed to decode unverified claims: {str(e)}")

            # Get expected audience and issuer from settings
            expected_audience = settings.AUTH0_AUDIENCE

            # Strip any trailing slash from ISSUER_BASE_URL to match token's "iss"
            issuer = settings.AUTH0_ISSUER
            expected_issuer = issuer
            
            # Get the unverified claims to check audience and issuer
            try:
                unverified_payload = jwt.get_unverified_claims(token)
                token_audience = unverified_payload.get('aud')
                token_issuer = unverified_payload.get('iss')
                logger.debug(f"Token audience: {token_audience}")
                logger.debug(f"Token issuer: {token_issuer}")
                logger.debug(f"Token expiration: {unverified_payload.get('exp')}")
                logger.debug(f"Token issued at: {unverified_payload.get('iat')}")
                logger.debug(f"Token subject: {unverified_payload.get('sub')}")
            except Exception as e:
                logger.error(f"Failed to get unverified claims: {str(e)}")
                raise exceptions.AuthenticationFailed(f'Failed to parse token claims: {str(e)}')

            # Check if we need to adjust expected values to match the token
            # For audience, it might be a string or list in the token
            if isinstance(token_audience, list) and expected_audience not in token_audience:
                logger.warning(f"Token audience {token_audience} does not match expected {expected_audience}")
                # If token audience is API identifier without protocol, try adding 'https://'
                if any(aud.replace('https://', '') == expected_audience.replace('https://', '') for aud in token_audience):
                    logger.info("Using audience from token instead of settings")
                    expected_audience = token_audience
            elif isinstance(token_audience, str) and expected_audience != token_audience:
                logger.warning(f"Token audience {token_audience} does not match expected {expected_audience}")
                # If they differ only by protocol (http vs https), use the token's version
                if token_audience.replace('https://', '') == expected_audience.replace('https://', ''):
                    logger.info("Using audience from token instead of settings")
                    expected_audience = token_audience
            
            # For issuer, check if they differ only by trailing slash
            if token_issuer and expected_issuer and token_issuer != expected_issuer:
                logger.warning(f"Token issuer {token_issuer} does not match expected {expected_issuer}")
                token_issuer_normalized = token_issuer[:-1] if token_issuer.endswith('/') else token_issuer
                expected_issuer_normalized = expected_issuer[:-1] if expected_issuer.endswith('/') else expected_issuer
                
                if token_issuer_normalized == expected_issuer_normalized:
                    logger.info("Using issuer from token instead of settings")
                    expected_issuer = token_issuer
            
            # Validate the JWT token using Auth0's public key with possibly adjusted values
            logger.debug(f"Decoding token audience={expected_audience}, issuer={expected_issuer}")
            payload = jwt.decode(
                token,
                rsa_key,
                algorithms=['RS256'],
                audience=expected_audience,
                issuer=expected_issuer
            )
            logger.debug(f"Token successfully decoded with payload: {payload}")

            return (payload, token)  # return the decoded payload and the token itself

        except jwt.ExpiredSignatureError:
            logger.error("Token has expired")
            raise exceptions.AuthenticationFailed('token is expired')
        except jwt.JWTClaimsError as e:
            logger.error(f"JWT claims error: {str(e)}")
            raise exceptions.AuthenticationFailed(f'Incorrect claims, please check the audience and issuer: {str(e)}')
        except Exception as e:
            logger.error(f"Token parsing failed with exception: {str(e)}")
            raise exceptions.AuthenticationFailed(f'Unable to parse token: {str(e)}')
            
    # Methods for OpenAPI schema
    def authenticate_header(self, request):
        return 'Bearer'
