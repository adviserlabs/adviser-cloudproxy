import json
import requests
from jose import jwt
from django.conf import settings
from django.core.cache import cache
from rest_framework import authentication, exceptions
from .utils.logger import get_structured_logger

logger = get_structured_logger()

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
        logger.debug("Authentication request details", extra={
            "operation": "authenticate",
            "request_path": request.path,
            "request_method": request.method,
            "request_headers": dict(request.headers)
        })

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
            logger.debug("Bypassing authentication for exempt path (component match)", extra={
                "operation": "authenticate",
                "request_path": current_path,
                "exempt_reason": "component_match"
            })
            return None

        # Additionally check with endswith for more flexibility
        for exempt_path in self.authentication_exempt_paths:
            if current_path.endswith(exempt_path) or current_path == exempt_path:
                logger.debug("Bypassing authentication for exempt path", extra={
                    "operation": "authenticate",
                    "request_path": current_path,
                    "exempt_path": exempt_path,
                    "exempt_reason": "exact_match"
                })
                return None

        auth = request.headers.get('Authorization', None)
        logger.debug("Authorization header check", extra={
            "operation": "authenticate",
            "request_path": request.path,
            "has_auth_header": auth is not None
        })

        if not auth:
            logger.warning("No Authorization header found", extra={
                "operation": "authenticate",
                "request_path": request.path,
                "error": "no_auth_header"
            })
            raise exceptions.AuthenticationFailed('Authentication credentials were not provided')

        try:
            parts = auth.split()
            if len(parts) == 2:
                token = parts[1]
            else:
                raise exceptions.AuthenticationFailed('Authorization malformed')
        except:
            logger.debug("Could not split authorization header", extra={
                "operation": "authenticate",
                "request_path": request.path,
                "auth_header": auth,
                "error": "malformed_auth_header"
            })
            raise exceptions.AuthenticationFailed('Authorization malformed')

        try:
            # Decode the JWT token
            payload, raw_token = self.decode_jwt(token)
            # Attach the decoded payload as user (this is now `request.user`)
            user = JWTUser(payload)
            # Create a token object with both token and payload (this is now `request.auth`)
            auth_token = JWTToken(raw_token, payload)

            logger.debug("Returning user/auth_token", extra={
                "operation": "authenticate",
                "request_path": request.path,
                "user_id": payload.get("sub"),
                "success": True
            })
            return (user, auth_token)  # Return user and token object
        except Exception as e:
            logger.error("Authentication failure", extra={
                "operation": "authenticate",
                "request_path": request.path,
                "error": str(e),
                "exception_type": e.__class__.__name__,
                "request_headers": dict(request.headers)
            })
            raise exceptions.AuthenticationFailed(f'Unable to parse token: {str(e)}')

    def decode_jwt(self, token):
        try:
            # Fetch the public key from Auth0 to verify the JWT
            header = jwt.get_unverified_header(token)
            logger.debug("Token header retrieved", extra={
                "operation": "decode_jwt",
                "token_header": header,
                "has_kid": "kid" in header if header else False
            })
            rsa_key = {}

            if 'kid' not in header:
                logger.error("Token header missing 'kid' field", extra={
                    "operation": "decode_jwt",
                    "error": "missing_kid_field",
                    "token_header": header
                })
                raise exceptions.AuthenticationFailed('Authorization malformed')

            # Get token expiration to calculate cache TTL
            import time
            try:
                unverified_payload = jwt.get_unverified_claims(token)
                token_exp = unverified_payload.get('exp', 0)
                current_time = int(time.time())

                # Calculate TTL: token expiration - current time - 10 minutes (600 seconds)
                # Minimum TTL of 60 seconds to avoid too-short caches
                cache_ttl = max(60, token_exp - current_time - 600)

                logger.debug("Calculated JWKS cache TTL from token expiration", extra={
                    "operation": "decode_jwt",
                    "token_exp": token_exp,
                    "current_time": current_time,
                    "cache_ttl": cache_ttl
                })
            except Exception as e:
                # Fallback to 1 hour if we can't read the token exp
                cache_ttl = 3600
                logger.warning("Failed to calculate cache TTL from token, using default", extra={
                    "operation": "decode_jwt",
                    "error": str(e),
                    "fallback_ttl": cache_ttl
                })

            # Get the key from Auth0 based on the 'kid'
            try:
                jwks_url = f"{settings.AUTH0_ISSUER}/.well-known/jwks.json"
                cache_key = f"auth0_jwks_{settings.AUTH0_ISSUER}"

                # Try to get JWKS from cache first
                jwks = cache.get(cache_key)

                if jwks is None:
                    # Cache miss - fetch from Auth0
                    logger.debug("Fetching JWKS from Auth0 (cache miss)", extra={
                        "operation": "decode_jwt",
                        "jwks_url": jwks_url,
                        "auth0_action": "fetch_jwks",
                        "cache_status": "miss"
                    })
                    response = requests.get(jwks_url)
                    jwks = response.json()

                    # Cache with dynamic TTL based on token expiration
                    cache.set(cache_key, jwks, cache_ttl)

                    logger.debug("JWKS response received and cached", extra={
                        "operation": "decode_jwt",
                        "jwks_response_status": response.status_code,
                        "auth0_action": "fetch_jwks",
                        "cache_status": "miss",
                        "cache_ttl": cache_ttl
                    })
                else:
                    logger.debug("JWKS retrieved from cache", extra={
                        "operation": "decode_jwt",
                        "auth0_action": "fetch_jwks",
                        "cache_status": "hit"
                    })

                for key in jwks['keys']:
                    if key['kid'] == header['kid']:
                        rsa_key = {
                            'kty': key['kty'],
                            'kid': key['kid'],
                            'use': key['use'],
                            'n': key['n'],
                            'e': key['e']
                        }
                        logger.debug("Found matching key with kid", extra={
                            "operation": "decode_jwt",
                            "key_id": key['kid'],
                            "auth0_action": "key_match"
                        })

            except requests.exceptions.RequestException as e:
                logger.error("Failed to fetch JWKS", extra={
                    "operation": "decode_jwt",
                    "error": str(e),
                    "exception_type": e.__class__.__name__,
                    "jwks_url": jwks_url
                })
                raise exceptions.AuthenticationFailed('Unable to find appropriate key')

            if not rsa_key:
                logger.error("No matching key found for kid", extra={
                    "operation": "decode_jwt",
                    "error": "no_matching_key",
                    "requested_kid": header.get('kid')
                })
                raise exceptions.AuthenticationFailed('Unable to find appropriate key')

            # Get unverified payload to check what claims are in the token
            try:
                unverified_payload = jwt.get_unverified_claims(token)
                #logger.debug("Unverified token claims", extra={
                #    "operation": "decode_jwt",
                #    "unverified_payload": unverified_payload
                #})
                #logger.debug("Token 'aud' claim", extra={
                #    "operation": "decode_jwt",
                #    "aud_claim": unverified_payload.get('aud')
                #})
                #logger.debug("Expected audience", extra={
                #    "operation": "decode_jwt",
                #    "expected_audience": settings.AUTH0_AUDIENCE
                #})
                #logger.debug("Token 'iss' claim", extra={
                #    "operation": "decode_jwt",
                #    "iss_claim": unverified_payload.get('iss')
                #})
            except Exception as e:
                logger.error("Failed to decode unverified claims", extra={
                    "operation": "decode_jwt",
                    "error": str(e),
                    "exception_type": e.__class__.__name__
                })

            # Get expected audience and issuer from settings
            expected_audience = settings.AUTH0_AUDIENCE

            issuer = settings.AUTH0_ISSUER
            expected_issuer = issuer

            # Get the unverified claims to check audience and issuer
            try:
                unverified_payload = jwt.get_unverified_claims(token)
                token_audience = unverified_payload.get('aud')
                token_issuer = unverified_payload.get('iss')
                logger.debug("Token claims extracted", extra={
                    "operation": "decode_jwt",
                    "token_audience": token_audience,
                    "token_issuer": token_issuer,
                    "token_expiration": unverified_payload.get('exp'),
                    "token_issued_at": unverified_payload.get('iat'),
                    "token_subject": unverified_payload.get('sub')
                })
            except Exception as e:
                logger.error("Failed to get unverified claims", extra={
                    "operation": "decode_jwt",
                    "error": str(e),
                    "exception_type": e.__class__.__name__
                })
                raise exceptions.AuthenticationFailed(f'Failed to parse token claims: {str(e)}')

            # Check if we need to adjust expected values to match the token
            # For audience, it might be a string or list in the token
            if isinstance(token_audience, list) and expected_audience not in token_audience:
                logger.warning("Token audience does not match expected (list)", extra={
                    "operation": "decode_jwt",
                    "token_audience": token_audience,
                    "expected_audience": expected_audience,
                    "warning": "audience_mismatch_list"
                })
                # If token audience is API identifier without protocol, try adding 'https://'
                if any(aud.replace('https://', '') == expected_audience.replace('https://', '') for aud in token_audience):
                    logger.info("Using audience from token instead of settings (list)", extra={
                        "operation": "decode_jwt",
                        "token_audience": token_audience,
                        "original_expected_audience": expected_audience,
                        "audience_adjusted": True
                    })
                    expected_audience = token_audience
            elif isinstance(token_audience, str) and expected_audience != token_audience:
                logger.warning("Token audience does not match expected (string)", extra={
                    "operation": "decode_jwt",
                    "token_audience": token_audience,
                    "expected_audience": expected_audience,
                    "warning": "audience_mismatch_string"
                })
                # If they differ only by protocol (http vs https), use the token's version
                if token_audience.replace('https://', '') == expected_audience.replace('https://', ''):
                    logger.info("Using audience from token instead of settings (string)", extra={
                        "operation": "decode_jwt",
                        "token_audience": token_audience,
                        "original_expected_audience": expected_audience,
                        "audience_adjusted": True
                    })
                    expected_audience = token_audience

            # For issuer, check if they differ only by trailing slash
            if token_issuer and expected_issuer:
                if token_issuer.rstrip('/') == expected_issuer.rstrip('/'):
                    logger.info("Using issuer from token instead of settings", extra={
                        "operation": "decode_jwt",
                        "token_issuer": token_issuer,
                        "original_expected_issuer": expected_issuer,
                        "issuer_adjusted": True
                    })
                    expected_issuer = token_issuer
                else:
                    logger.warning("Token issuer does not match expected", extra={
                        "operation": "decode_jwt",
                        "token_issuer": token_issuer,
                        "expected_issuer": expected_issuer,
                        "warning": "issuer_mismatch"
                    })

            # Validate the JWT token using Auth0's public key with possibly adjusted values
            logger.debug("Decoding token with final parameters", extra={
                "operation": "decode_jwt",
                "final_audience": expected_audience,
                "final_issuer": expected_issuer,
                "algorithms": ["RS256"]
            })
            payload = jwt.decode(
                token,
                rsa_key,
                algorithms=['RS256'],
                audience=expected_audience,
                issuer=expected_issuer
            )
            logger.debug("Token successfully decoded", extra={
                "operation": "decode_jwt",
                "token_subject": payload.get("sub"),
                "token_audience": payload.get("aud"),
                "token_issuer": payload.get("iss"),
                "success": True
            })

            return (payload, token)  # return the decoded payload and the token itself

        except jwt.ExpiredSignatureError:
            logger.error("Token has expired", extra={
                "operation": "decode_jwt",
                "error": "token_expired",
                "exception_type": "ExpiredSignatureError"
            })
            raise exceptions.AuthenticationFailed('token is expired')
        except jwt.JWTClaimsError as e:
            logger.error("JWT claims error", extra={
                "operation": "decode_jwt",
                "error": str(e),
                "exception_type": "JWTClaimsError"
            })
            raise exceptions.AuthenticationFailed(f'Incorrect claims, please check the audience and issuer: {str(e)}')
        except Exception as e:
            logger.error("Token parsing failed with exception", extra={
                "operation": "decode_jwt",
                "error": str(e),
                "exception_type": e.__class__.__name__
            })
            raise exceptions.AuthenticationFailed(f'Unable to parse token: {str(e)}')

    # Methods for OpenAPI schema
    def authenticate_header(self, request):
        return 'Bearer'
