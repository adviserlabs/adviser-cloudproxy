# Adviser Cloud Proxy

This does the heavy lifting for cluster and job creations/deletions for a
thin client.

## Setup Instructions

### Prerequisites
- Python 3.x
- pip (Python package manager)

### .env File

Put this into your .env:

```
AUDIENCE=https://adviser.sh
ISSUER_BASE_URL=https://adviserlabs.us.auth0.com/
```

### Installation Steps
```bash
git clone --recurse-submodules git@github.com:adviserlabs/adviser-cloudproxy.git
# Git pull along with submodules
git submodule update --init --recursive

# Set up Django
python -m venv venv  # First time only
source venv/bin/activate
pip install -r requirements.txt

# Set up skypilot
conda activate sky # May or may not need
cd private_skypilot
pip install -e ".[aws]"
pip install -e ".[azure]"

# Run server
python3 manage.py runserver
```
