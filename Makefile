# Environment Settings
SHELL := /bin/bash

# Set the default goal when make is run without arguments
.DEFAULT_GOAL := help

REGION ?= us-west-2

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

.PHONY: docker
docker:
	aws ecr get-login-password --region ${REGION} | docker login --username AWS --password-stdin 890742587195.dkr.ecr.${REGION}.amazonaws.com
	docker build -t adviser-cloudproxy .
	docker tag adviser-cloudproxy:latest 890742587195.dkr.ecr.${REGION}.amazonaws.com/adviser-cloudproxy:latest
	docker push 890742587195.dkr.ecr.${REGION}.amazonaws.com/adviser-cloudproxy:latest
