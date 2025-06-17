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
DATABASE_URL=mysql+pymysql://admin:....@adviser-stage-backend-db.cnqc0gcu6ssu.us-west-2.rds.amazonaws.com:3306/adviser
MYSQL_USERNAME=admin
MYSQL_PWD=...
MYSQL_HOST=adviser-stage-backend-db.cnqc0gcu6ssu.us-west-2.rds.amazonaws.com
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

# ADVISER_PHASE=BETA means no-one will ever have to pay on this environment
ADVISER_PHASE=BETA
```

### Installation Steps

```bash
# sudo dnf -y install git python rsync # may be needed first
git clone --recurse-submodules git@github.com:adviserlabs/adviser-cloudproxy.git
cd adviser-cloudproxy

# Set up Django
python -m venv venv  # First time only
source venv/bin/activate
pip install -r requirements.txt

# Set up skypilot - MAKE SURE IN THE VENV if you came here from the future!
(
    cd private_skypilot/
    git pull --tags      #get all the tags, not needed at first, but will be needed later on
    git checkout v0.9.3  #TODO, update this if we update to a later version of skypilot
    pip install -e ".[aws]"
    pip install -e ".[azure]"
)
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

# ADVISER_PHASE=BETA means no-one will ever have to pay on this cluster
#ADVISER_PHASE=BETA
```

Start server with logs into acp.log:

```bash
./start_server.sh prod
```

## Project Structure Overview

The project follows Django's standard architecture with a focus on the API
layer. Here's how the key components interact:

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

4. **Utils** (`api/utils/`)
   - Cloud provider utilities (AWS, Azure)
   - Authentication and authorization helpers
   - Database interaction utilities
   - Background workers for cluster and job operations
   - File handling and storage utilities
   - Logging and common utility functions

5. **Services**  (`api/services/`)
   - Cloud service abstractions (AWS, Azure, cluster management)
   - Database service layer
   - Job execution and management services
   - Business logic separated from views

6. **Middlewares** (`api/middlewares/`)
   - User activation status validation
   - Payment information verification
   - Permission and authorization checks
   - Request preprocessing and validation

### API Documentation

The API documentation is available at the following endpoints:

- Swagger UI: http://localhost:8000/api/docs/
- ReDoc: http://localhost:8000/api/redoc/
- OpenAPI Schema: http://localhost:8000/api/schema/

The documentation provides details about all available endpoints,
request/response formats, and allows for testing the API directly from the
browser.

