# Adviser Cloud Proxy

This does the heavy lifting for cluster and job creations/deletions for a
thin client.

## Production/Development Environmnet Setup Instructions

### .env File

Put this into your .env:

```
AUDIENCE=https://adviser.sh
ISSUER_BASE_URL=https://adviserlabs.us.auth0.com/
BACKEND_URL=http://localhost:3000
MAX_WORKER_PROCESSES=4 
PRIVATE_IP=127.0.0.1
LOG_LEVEL=DEBUG
SECRET_KEY=***REMOVED***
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

You may need to apply migrations before running for the first time. If you forget,
the server will tell you:

```bash
You have 18 unapplied migration(s). Your project may not work properly until
you apply the migrations for app(s): admin, auth, contenttypes, sessions. Run
'python manage.py migrate' to apply them.

Quit the server with CONTROL-C.

^C(venv) [ec2-user@ip-172-31-31-201 adviser-cloudproxy]$ python manage.py migrate
https://adviser.sh
Operations to perform:
  Apply all migrations: admin, auth, contenttypes, sessions
Running migrations:
  Applying contenttypes.0001_initial... OK
  Applying auth.0001_initial... OK
...
  Applying auth.0011_update_proxy_permissions... OK
  Applying auth.0012_alter_user_first_name_max_length... OK
  Applying sessions.0001_initial... OK
```

### Run server Development

```bash
python manage.py runserver   #DEVELOPMENT!
```

### Run server Production

```bash
# first SSH to your Cloudproxy EC2 instance ensure you use -A flag
ssh -A -i Adviser-CloudProxy.pem ec2-user@ec2-13-58-54-103.us-east-2.compute.amazonaws.com

cd adviser-cloudproxy
git pull
```

Add env file
```
AUDIENCE=https://adviser.sh
ISSUER_BASE_URL=https://adviserlabs.us.auth0.com/
BACKEND_URL=https://api.adviser.sh
MAX_WORKER_PROCESSES=4 
PRIVATE_IP=
LOG_LEVEL=INFO
SECRET_KEY=
```

Start server with logs into acp.log:

```bash
# logfile
mv acp.log acp.log.bak 2>/dev/null
# kill old server
ps ax | grep "manage.py runserver" | grep -v grep | awk '{print "kill "$1}' | sh
# start new server stay in adviser-cloudproxy dir after
cd adviser-cloudproxy
( . venv/bin/activate && python manage.py runserver 0.0.0.0:8000 > ../acp.log 2>&1 & disown %1 )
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
3. Call cluster create endpoint similar to below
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

