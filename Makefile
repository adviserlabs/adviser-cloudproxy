# Environment Settings
SHELL := /bin/bash

# Set the default goal when make is run without arguments
.DEFAULT_GOAL := help

# Help command
.PHONY: help
help:
	@echo "Adviser CLI Build System"
	@echo ""
	@echo "Usage:"
	@echo "  make fmt      - Format the code"

# Format command
.PHONY: fmt
fmt:
	@echo "Formatting..."
	@echo "Removing errant whitespace..."
	@find api -name '*.py' -print -exec sed -i '' 's/ *$$//' {} \;
	@echo "Do \`git diff\` to understand any changes fmt did."

# Run all tasks
.PHONY: all
all: fmt
