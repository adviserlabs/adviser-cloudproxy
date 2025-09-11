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
    echo "  uv run manage.py runserver"
    echo "or"
    echo "  ./start_server.sh"
    exit 1
fi

echo ""

# Run the integration tests
echo "Running integration tests..."
cd "$SCRIPT_DIR"

# Track overall success
OVERALL_SUCCESS=0

# Run API integration tests
echo "=== API Integration Tests ==="
if python3 integration_tests.py "$URL"; then
    echo "✅ API integration tests passed!"
    API_SUCCESS=0
else
    echo "❌ API integration tests failed!"
    API_SUCCESS=1
    OVERALL_SUCCESS=1
fi

echo ""

# Run logging integration tests
echo "=== Logging Integration Tests ==="
if python3 test_logging_integration.py; then
    echo "✅ Logging integration tests passed!"
    LOGGING_SUCCESS=0
else
    echo "❌ Logging integration tests failed!"
    LOGGING_SUCCESS=1
    OVERALL_SUCCESS=1
fi

echo ""
echo "=== Test Summary ==="
echo "API Integration Tests: $([ $API_SUCCESS -eq 0 ] && echo "PASSED" || echo "FAILED")"
echo "Logging Integration Tests: $([ $LOGGING_SUCCESS -eq 0 ] && echo "PASSED" || echo "FAILED")"
echo ""

if [ $OVERALL_SUCCESS -eq 0 ]; then
    echo "✅ All integration tests passed!"
    exit 0
else
    echo "❌ Some integration tests failed!"
    exit 1
fi
