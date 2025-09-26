import boto3
import os


def get_secret(key: str) -> str:
    return client().get_secret_value(SecretId=key)['SecretString']

def put_secret(key: str, value: str):
    try:
        client().get_secret_value(SecretId=key)
        exists = True
    except:
        exists = False

    if exists:
        client().update_secret(SecretId=key, SecretString=value)
    else:
        client().create_secret(Name=key, SecretString=value)

def delete_secret(key: str):
    client().delete_secret(SecretId=key, ForceDeleteWithoutRecovery=True)

def client():
    session = boto3.session.Session()
    region_name = 'us-east-2' if os.environ['ADVISER_ENV'] == 'prod' else 'us-west-2'
    return session.client(service_name='secretsmanager', region_name=region_name)

def aws_secret_access_key_key(org_id: str, store_name: str) -> str:
    return f"{org_id}/stores/{store_name}/aws_secret_access_key"

def azure_client_secret_key(org_id: str, store_name: str) -> str:
    return f"{org_id}/stores/{store_name}/azure_client_secret"
