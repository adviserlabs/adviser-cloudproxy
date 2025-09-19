#!/bin/bash

set -e

runMode=${1-NIL}

if [[ $runMode == "NIL" ]] ; then
	echo "usage $0 [dev|prod]"
	echo "  $0 dev    # start server in dev mode"
	echo "  $0 prod   # start server in prod mode"
	exit 255
fi

# Activate virtual environment if it exists
uv venv --allow-existing
source .venv/bin/activate

# Set up SkyPilot
(
    cd private_skypilot/
    uv pip install --prerelease allow azure-cli
    uv pip install -e ".[aws,azure]"
)

# Build the Adviser Runner
( cd adviser_runner && make linux )

# Skypilot API server needs AWS and Azure credentials
source .env && export $(grep '^[^#=]\+=' .env | grep -o '^[^=]\+')

# Restart Skypilot
echo " - Stopping Skypilot, it will restart shortly"
ps axww | grep -i sky | grep -v grep | awk '{print "kill "$1}' | sh
sleep 1
ps axww | grep -i sky | grep -v grep | awk '{print "kill "$1}' | sh

# Get Skypilot API server up or check its state
# TODO: it will send its logs locally, send them to central loc
sky check azure aws
sky status

if [[ $runMode == "dev" ]] ; then
	echo 'DEV MODE!!! before restart -----' ; ps fux
	echo '' ; ( cd .. && mv acp.log acp.log.bak ) || echo " x Moving Logs Failure, probably fine. Continuing anyway."

	# shut down previous server
	ps axww | grep "manage.py runserver" | grep -v grep | awk '{print "kill "$1}' | sh

	( source .venv/bin/activate && uv run --no-dev --locked manage.py runserver 0.0.0.0:8000 > ../acp.log 2>&1 & disown %1 )
	sleep 1 ; echo '' ; echo 'DEV MODE!!! after restart -----' ; ps fux
else
	echo "Starting ACP API in production mode..."

	# Ensure Django settings module is set
	export DJANGO_SETTINGS_MODULE="adviser_cloud_proxy.settings"

	source .venv/bin/activate

	# Start Gunicorn with our configuration
	exec gunicorn -c gunicorn_config.py "adviser_cloud_proxy.wsgi:application" >> ../acp.log 2>&1 &
	disown %1

	sleep 1
	echo "App started. See it with 'ps fux'"
	ps fux
fi
