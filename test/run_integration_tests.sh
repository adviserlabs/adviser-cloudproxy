#!/bin/bash

# Integration Test Runner for Adviser CloudProxy

set -e

# Default values
DEFAULT_URL="http://localhost:8000"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Parse arguments
URL="${1:-$DEFAULT_URL}"

echo "=================================="
echo "Adviser CloudProxy Integration Tests"
echo "=================================="
echo "Target URL: $URL (change with cmdline arg)"
echo "Script Dir: $SCRIPT_DIR"
echo ""

# Check if the service is running
echo "Checking if service is available..."
if curl -s -f "$URL/api/health/" > /dev/null 2>&1; then
    echo "✓ Service is running at $URL"
else
    echo "❌ Service is not available at $URL"
    echo ""
    echo "Please ensure the service is running with:"
    echo "  python manage.py runserver"
    echo "or"
    echo "  ./start_server.sh"
    exit 1
fi

echo ""

# Run the integration tests
echo "Running integration tests..."
cd "$SCRIPT_DIR"

if python3 integration_tests.py "$URL"; then
    echo ""
    echo "✅ All integration tests passed!"
    exit 0
else
    echo ""
    echo "❌ Some integration tests failed!"
    exit 1
fi
