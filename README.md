# Adviser Cloud Proxy

This does the heavy lifting for cluster and job creations/deletions for a
thin client.

## Stage/Dev Environment Setup Instructions

### .env File

Get the .env from AdviserSync (for now) and later will go in AWS Secrets
Manager. THIS IS IMPORTANT.  Nothing will work if you don't do this. Put it in
the directory where you check out the code.

### Installation Steps

```bash
# may be needed first
# sudo dnf -y install git rsync go make
# curl -LsSf https://astral.sh/uv/install.sh | sh

git clone --recurse-submodules git@github.com:adviserlabs/adviser-cloudproxy.git
cd adviser-cloudproxy

# this gets us on a special Adviser-specific branch with fixes
git submodule set-branch -b <release-branch> private_skypilot
git submodule sync
git submodule update --init --remote private_skypilot

# Set up Django
uv venv
source .venv/bin/activate

# Build the Adviser Runner
( cd adviser_runner && make linux )
```

### Migrations

For first time running migrations

1. Run `uv run manage.py makemigrations api`
1. Run `uv run manage.py migrate`
1. If above didn't work and migrations folder only contains an initial migration, delete migrations folder and rerun the commands.

For future migrations after modifying `api/models.py`:

1. Run `uv run manage.py makemigrations api --name descriptive_migration_name`
1. Run `uv run manage.py migrate`

### Run server Development

```bash
./start_server.sh
```

## Self-Hosting

To self-host the Adviser Cloud Proxy, follow these steps:

### Prerequisites

- Python 3.9 or higher
- PostgreSQL database
- Cloud provider credentials (AWS and/or Azure)
- Domain name (optional, for production deployment)

### Configuration

1. **Environment Variables**

   Copy the example environment file and configure it:
   ```bash
   cp .env.example .env
   ```

   Key variables to configure:
   - `DATABASE_URL`: PostgreSQL connection string
   - `SECRET_KEY`: Django secret key (generate a secure random string)
   - `ALLOWED_HOSTS`: Comma-separated list of allowed hostnames
   - `DEBUG`: Set to `False` for production
   - AWS credentials: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION`
   - Azure credentials: `AZURE_SUBSCRIPTION_ID`, `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`

2. **Database Setup**

   Create a PostgreSQL database and run migrations:
   ```bash
   uv run manage.py migrate
   ```

### Running in Production

#### Using Gunicorn

```bash
uv run gunicorn adviser_cloudproxy.wsgi:application --bind 0.0.0.0:8000 --workers 4
```

#### Using Docker

Build and run the Docker container:
```bash
docker build -t adviser-cloudproxy .
docker run -p 8000:8000 --env-file .env adviser-cloudproxy
```

### Security Considerations

- Always use HTTPS in production
- Keep `DEBUG=False` in production
- Use strong, random `SECRET_KEY`
- Restrict database access to localhost or trusted networks
- Regularly update dependencies
- Configure firewall rules to limit access to necessary ports only
- Use environment-specific cloud credentials with minimal required permissions

### Monitoring and Logging

- Configure Django logging in `settings.py`
- Use cloud provider monitoring tools (CloudWatch for AWS, Azure Monitor for Azure)
- Set up alerts for critical errors and resource usage
- Monitor database performance and connection pools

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
