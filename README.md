# Adviser Cloud Proxy

This does the heavy lifting for cluster and job creations/deletions for a
thin client.

## Stage/Dev Environmnet Setup Instructions

### .env File

Put this into your .env:

```
# Auth0 config, API keys, secrets
AUTH0_AUDIENCE=stage.adviser.sh
ISSUER_BASE_URL=https://dev-le2qzrlppauyhn68.us.auth0.com
AUTH0_MANAGEMENT_CLIENT_ID=SbZAEL5VPIaRHUSPphjRrCDI6dssYQ7T
AUTH0_MANAGEMENT_CLIENT_SECRET=***REMOVED***
AUTH0_ADVISER_WEB_CLIENT_ID=DERwNUVwlDh3j9lf2d2aEbHSyzM4KSd9
AUTH0_ADVISER_WEB_CLIENT_SECRET=***REMOVED***
AUTH0_DB_CONNECTION=Username-Password-Authentication
AUTH0_BETA_USER_ROLE=***REMOVED***

# Database - DATABASE_URL may be deprecated
DATABASE_URL=mysql+pymysql://admin:***REMOVED***@adviser-stage-backend-db.cnqc0gcu6ssu.us-west-2.rds.amazonaws.com:3306/adviser
MYSQL_USERNAME=admin
MYSQL_PWD=***REMOVED***
MYSQL_HOST=adviser-stage-backend-db.cnqc0gcu6ssu.us-west-2.rds.amazonaws.com
MYSQL_DBNAME=adviser

# Stripe API keys
STRIPE_PUBLISHABLE_KEY=***REMOVED***
STRIPE_SECRET_KEY=***REMOVED***
# What is this?
STRIPE_CUSTOMER_API_KEY=***REMOVED***

# AWS secrets - yes EAST for both prod/stage
AWS_ACCESS_KEY_ID=***REMOVED***
AWS_SECRET_ACCESS_KEY=***REMOVED***
AWS_REGION=us-east-2

# Azure secrets - can turn off Azure entirely with ENABLE_AZURE=False
AZURE_CLIENT_ID=2a16989a-a38b-4637-96ca-96fddb14f73f
AZURE_CLIENT_SECRET=***REMOVED***
AZURE_TENANT_ID=a1114349-5a96-40ce-8ad6-2c44c7d2b78a
AZURE_SUBSCRIPTION_ID=48cf3128-df3e-4543-b9c5-39aec028649b
ENABLE_AZURE=True

# the web GUI
FRONTEND_URL=http://console.stage.adviser.sh

# Django-related config
ADVISER_ENV=stage
LOG_LEVEL=DEBUG
MAX_WORKER_PROCESSES=4
PRIVATE_IP='*'
SECRET_KEY=***REMOVED***

# PHASE=BETA means no-one will ever have to pay on this environment
PHASE=BETA
```

### Installation Steps

```bash
# sudo dnf -y install git python rsync # may be needed first
git clone --recurse-submodules git@github.com:adviserlabs/adviser-cloudproxy.git && cd adviser-cloudproxy

# Set up Django
python -m venv venv  # First time only
source venv/bin/activate
pip install -r requirements.txt

# Set up skypilot - make sure still in the venv
cd private_skypilot
pip install -e ".[aws]"
pip install -e ".[azure]"
```

Be sure whenever you start the server, that you've activated the Virtual Env in the
venv directory!

### Migrations

For first time running migrations

1. Run `python manage.py makemigrations api`
1. Run `python manage.py migrate`
1. If above didn't work and migrations folder only contains an initial migration, delete migrations folder and rerun the commands.

For future migrations after modifying `api/models.py`:

1. Run `python manage.py makemigrations api --name descriptive_migration_name`
1. Run `python manage.py migrate`

### Run server Development

```bash
python manage.py runserver   #DEVELOPMENT!
```

### Run server Production

```bash
cd adviser-cloudproxy
git pull    # ensure running latest code
```

Add .env file. This is chock full of secrets, so get the real thing from an authoritative person.
But for reference, it looks a bit like this:

```
# Auth0 config, API keys, secrets
AUTH0_AUDIENCE=https://adviser.sh
ISSUER_BASE_URL=https://adviserlabs.us.auth0.com/
AUTH0_MANAGEMENT_CLIENT_ID=...
AUTH0_MANAGEMENT_CLIENT_SECRET=.....
AUTH0_ADVISER_WEB_CLIENT_ID=...
AUTH0_ADVISER_WEB_CLIENT_SECRET=...
AUTH0_DB_CONNECTION=Username-Password-Authentication
AUTH0_BETA_USER_ROLE=...

# Database
DATABASE_URL=mysql+pymysql://...prod-backend-db.cj4egkaaqbpz.us-east-2.rds.amazonaws.com:3306/adviser
MYSQL_USERNAME=admin
MYSQL_PWD=...
MYSQL_HOST=adviser-prod-backend-db.cj4egkaaqbpz.us-east-2.rds.amazonaws.com
MYSQL_DBNAME=adviser

# Stripe API keys
STRIPE_PUBLISHABLE_KEY=...
STRIPE_SECRET_KEY=...
# What is this?
STRIPE_CUSTOMER_API_KEY=...

# AWS secrets - yes EAST for both prod/stage
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=.........
AWS_REGION=us-east-2

# Azure secrets - can turn off Azure entirely with ENABLE_AZURE=False
AZURE_CLIENT_ID=...-...-...-...-...
AZURE_CLIENT_SECRET=....
AZURE_TENANT_ID=a1114349-...-...-...-...
AZURE_SUBSCRIPTION_ID=48cf3128-...-...-...-...
ENABLE_AZURE=True

# the web GUI
FRONTEND_URL=https://console.prod.adviser.sh

# Django-related config
ADVISER_ENV=prod
LOG_LEVEL=INFO
MAX_WORKER_PROCESSES=4
PRIVATE_IP='*'
SECRET_KEY=......

# PHASE=BETA means no-one will ever have to pay on this cluster
#PHASE=BETA
```

Start server with logs into acp.log:

```bash
./start_server.sh prod
```

## Project Structure Overview

The project follows Django's standard architecture with a focus on the API layer. Here's how the key components interact:

### API Layer Components

1. **Serializers** (`api/serializers/`)

   - Handle data validation and deserialization

2. **Views** (`api/views/`)

   - Handle HTTP requests and responses
   - Implement business logic
   - Use serializers to process incoming/outgoing data

3. **URLs** (`api/urls.py`)
   - Maps URL patterns to view classes
   - Defines API endpoints
   - Routes incoming requests to appropriate views

### API Documentation

The API documentation is available at the following endpoints:

- Swagger UI: http://localhost:8000/api/docs/
- ReDoc: http://localhost:8000/api/redoc/
- OpenAPI Schema: http://localhost:8000/api/schema/

The documentation provides details about all available endpoints, request/response formats, and allows for testing the API directly from the browser.

### Interaction Flow

1. A client makes an HTTP request to a specific URL endpoint
2. `urls.py` matches the URL pattern and routes the request to the appropriate view
3. The view:
   - Processes the request
   - Uses serializers to validate and transform data
   - Performs business logic
   - Returns an HTTP response

## Routes

To test this:

1. Log in and note down access token
1. Get a temporary aws access key by calling adviser backend's endpoint.
   ![](images/access-key.png)
1. Call cluster create endpoint similar to below

```bash
export BEARER_TOKEN=temp_access_token_from_above
export ACCESS_KEY_ID=access_key_id_from_above
export SECRET_ACCESS_KEY=secret_access_key_from_above
export SESSION_TOKEN=session_token_from_above
export WORK_DIR_ZIPFILE=${PWD}/workdir_zipfile.zip

curl -X POST \
  http://localhost:8000/api/v1/cluster/create/ \
  -H "Authorization: Bearer ${BEARER_TOKEN}" \
  -F "cluster_id=2" \
  -F "cluster_name=new_adviser_test_1" \
  -F "cloud=aws" \
  -F "region=us-west-2" \
  -F "instance_type=t2.medium" \
  -F "work_dir=." \
  -F "setup=ls" \
  -F "aws_access_key_id=${ACCESS_KEY_ID}" \
  -F "aws_secret_access_key=${SECRET_ACCESS_KEY}" \
  -F "aws_session_token=${SESSION_TOKEN}" \
  -F "zip_file=@${WORK_DIR_ZIPFILE};type=application/zip"
```

3. Call adviser run similar to below

```bash
export BEARER_TOKEN=temp_access_token_from_above
export ACCESS_KEY_ID=access_key_id_from_above
export SECRET_ACCESS_KEY=secret_access_key_from_above
export SESSION_TOKEN=session_token_from_above

curl -X POST http://localhost:8000/api/job/run/ \
	-H "Authorization: Bearer ${BEARER_TOKEN}" \
  -H "Content-Type: application/json" \
  -d '{
    "cluster_name": "new_adviser_test_1",
    "cloud": "aws",
    "region": "us-west-2",
    "instance_type": "t2.medium",
    "work_dir": ".",
    "aws_access_key_id": "${ACCESS_KEY_ID}",
    "aws_secret_access_key": "${SECRET_ACCESS_KEY}",
    "aws_session_token": "${SESSION_TOKEN}",
    "run_command": "ls"
  }'

```

4. Call cluster delete endpoint similar to below

```bash
export BEARER_TOKEN=temp_access_token_from_above
export ACCESS_KEY_ID=access_key_id_from_above
export SECRET_ACCESS_KEY=secret_access_key_from_above
export SESSION_TOKEN=session_token_from_above
curl -X POST http://localhost:8000/api/v1/cluster/delete/ \
	-H "Authorization: Bearer ${BEARER_TOKEN}" \
-H "Content-Type: application/json" \
-d '{
  "cluster_name": "new_adviser_test_1",
  "aws_credentials": {
    "aws_access_key_id": "${ACCESS_KEY_ID}",
    "aws_secret_access_key": "${SECRET_ACCESS_KEY}",
    "aws_session_token": "${SESSION_TOKEN}"
  }
}'
```
