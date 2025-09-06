# Adviser Cloud Proxy

This does the heavy lifting for cluster and job creations/deletions for a
thin client.

## Stage/Dev Environmnet Setup Instructions

### .env File

Get the .env from AdviserSync (for now) and later will go in AWS Secrets
Manager. THIS IS IMPORTANT.  Nothing will work if you don't do this. Put it in
the directory where you check out the code.

### Installation Steps

```bash
# sudo dnf -y install git python rsync go make # may be needed first
git clone --recurse-submodules git@github.com:adviserlabs/adviser-cloudproxy.git
cd adviser-cloudproxy

# this gets us on a special Adviser-specific 0.9.3 branch with fixes
git submodule set-branch -b releases/0.9.3 private_skypilot
git submodule sync
git submodule update --init --remote private_skypilot


# Set up Django
python -m venv venv  # First time only
source venv/bin/activate
pip install -r requirements.txt

# Set up skypilot - MAKE SURE IN THE VENV if you came here from the future!
(
    cd private_skypilot/
    # the following has been replaced by above
    # git pull --tags      #get all the tags, not needed at first, but will be needed later on
    # git checkout v0.9.3  #TODO, update this if we update to a later version of skypilot
    pip install -e ".[aws]"
    pip install -e ".[azure]"
)

# Build the Adviser Runner
( cd adviser_runner && make linux )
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

