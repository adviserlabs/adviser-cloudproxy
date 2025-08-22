#!/bin/bash

runMode=${1-NIL}

if [[ $runMode == "NIL" ]] ; then
	echo "usage $0 [dev|prod]"
	echo "  $0 dev    # start server in dev mode"
	echo "  $0 prod   # start server in prod mode"
	exit 255
fi

if [[ $runMode == "dev" ]] ; then
	echo 'DEV MODE!!! before restart -----' ; ps fux
	echo '' ; ( cd .. && mv acp.log acp.log.bak )

	# Skypilot API server needs AWS and Azure credentials
	source .env && export $(grep '^[^#=]\+=' .env | grep -o '^[^=]\+')

	# Restart Skypilot
	echo " - Restarting Skypilot"
	ps axww | grep -i sky | grep -v grep | awk '{print "kill "$1}' | bash
	sleep 1
	ps axww | grep -i sky | grep -v grep | awk '{print "kill "$1}' | bash

	# Get Skypilot API server up or check its state
	# TODO: it will send its logs locally, send them to central loc
	sky check azure aws
	sky status

	ps axww | grep "manage.py runserver" | grep -v grep | awk '{print "kill "$1}' | sh
	( . ./venv/bin/activate && python manage.py runserver 0.0.0.0:8000 > ../acp.log 2>&1 & disown %1 )
	sleep 1 ; echo '' ; echo 'DEV MODE!!! after restart -----' ; ps fux
else
	echo "Starting ACP API in production mode..."

	# Activate virtual environment if it exists
	if [ -d "venv" ]; then
	    source venv/bin/activate
	    echo "Virtual environment activated."
	fi

	# Ensure Django settings module is set
	export DJANGO_SETTINGS_MODULE="adviser_cloud_proxy.settings"

	# Skypilot API server needs AWS and Azure credentials
	source .env && export $(grep '^[^#=]\+=' .env | grep -o '^[^=]\+')

	# Get Skypilot API server up or check its state
	# TODO: it will send its logs locally, send them to central loc
	sky check azure aws
	sky status

	# Start Gunicorn with our configuration
	exec gunicorn -c gunicorn_config.py "adviser_cloud_proxy.wsgi:application" >> ../acp.log 2>&1 &
	disown %1

	sleep 1
	echo "App started. See it with 'ps fux'"
	ps fux
fi
