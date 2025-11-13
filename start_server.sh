#!/bin/bash

set -e

uv sync

# Build the Adviser Runner
( cd adviser_runner && make linux )

# We need root AWS and Azure credentials to provision new customer accounts
source .env && export $(grep '^[^#=]\+=' .env | grep -o '^[^=]\+')

# Restart Skypilot
echo " - Stopping Skypilot, it will restart shortly"
pkill -f sky || echo " x Skypilot API not already running."
sleep 1
pkill -f sky || echo " x Skypilot API not already running. Again."

# This needs to happen now with the .env credentials sourced above.
# Also this is a good sanity check that Azure+AWS both have proper credentials.
echo " - Starting Skypilot API server again."
uv run sky check azure aws

echo " - Starting Dev Server."
uv run manage.py runserver 0.0.0.0:8000
echo " + Dev server stopped."
