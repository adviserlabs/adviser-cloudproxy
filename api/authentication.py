import json
import requests
from jose import jwt
from django.conf import settings
from rest_framework import authentication, exceptions

class JWTUser:
    def __init__(self, payload):
        self.payload = payload
        self.id = payload.get("sub")  # or any unique identifier
        self._is_authenticated = True

    @property
    def is_authenticated(self):
        return self._is_authenticated

class JWTAuthentication(authentication.BaseAuthentication):
    def authenticate(self, request):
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
        print("Expected audience:", settings.AUTH0_AUDIENCE)
        print("Expected issuer:", settings.AUTH0_ISSUER)
        print("Decoded token claims:", jwt.get_unverified_claims(token))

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
            try:
                print("Expected audience:", settings.AUTH0_AUDIENCE)
                print("Expected issuer:", settings.AUTH0_ISSUER)
                print("Decoded token claims:", jwt.get_unverified_claims(token))
                # Fetch the public key from Auth0 to verify the JWT
                header = jwt.get_unverified_header(token)
                rsa_key = {}

                if 'kid' not in header:
                    raise exceptions.AuthenticationFailed('Authorization malformed')

                # Get the key from Auth0 based on the 'kid'
                try:
                    response = requests.get(f"{settings.AUTH0_ISSUER}/.well-known/jwks.json")
                    jwks = response.json()
                    print("JWKS:", jwks)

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

                # Validate the JWT token using Auth0's public key
                payload = jwt.decode(
                    token,
                    rsa_key,
                    algorithms=['RS256'],
                    audience=settings.AUTH0_AUDIENCE,
                    issuer=settings.AUTH0_ISSUER
                )


                return (payload, token)  # return the decoded payload and the token itself

            except jwt.ExpiredSignatureError:
                raise exceptions.AuthenticationFailed('token is expired')
            except jwt.JWTClaimsError:
                raise exceptions.AuthenticationFailed('Incorrect claims, please check the audience and issuer')
            except Exception as e:
                raise exceptions.AuthenticationFailed(f'Unable to parse token: {str(e)}')
