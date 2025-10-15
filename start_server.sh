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

# This is how Skypilot API server (et al) get installed
uv sync

# Build the Adviser Runner
( cd adviser_runner && make linux )

# Skypilot API server needs root AWS and Azure credentials to provision new customer accounts
source .env && export $(grep '^[^#=]\+=' .env | grep -o '^[^=]\+')

# Restart Skypilot
echo " - Stopping Skypilot, it will restart shortly"
pkill -f sky || echo " x Skypilot API not already running."
sleep 1
pkill -f sky || echo " x Skypilot API not already running. Again."

# This needs to happen now with the .env credentials sourced above.
# Also this is a good sanity check that Azure+AWS both have proper credentials.
echo " - Starting Skypilot API server again."
sky check azure aws

if [[ $runMode == "dev" ]] ; then
	echo '' ; ( cd .. && mv acp.log acp.log.bak ) || echo " x Moving Logs Failure, probably fine. Continuing anyway."

	# shut down previous server
	echo " - Killing old dev server."
	pkill -f manage.py || echo " x Old Dev server not running."

	echo " - Starting Dev Server."
	uv run manage.py runserver 0.0.0.0:8000
	echo " + Dev server stopped."
else
	echo " - Stopping Gunicorn, it will restart shortly"
	pkill gunicorn && while (echo > /dev/tcp/localhost/8000) 2>/dev/null; do sleep 1; done || echo " x Gunicorn not already running."

	echo " - Starting ACP API in production mode..."

	# Ensure Django settings module is set
	export DJANGO_SETTINGS_MODULE="adviser_cloud_proxy.settings"

	# Start Gunicorn with our configuration
	exec gunicorn -c gunicorn_config.py "adviser_cloud_proxy.wsgi:application" >> ../acp.log 2>&1 &
	disown %1

	sleep 1
	echo " + App started. See it with 'ps fux'"
fi
