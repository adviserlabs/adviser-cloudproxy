# Variables
BINARY_NAME=adviser_runner
BUILD_DIR=build
SRC_DIR=.

.PHONY: help all build clean fmt tidy bootstrap linux win mac

# Make help the actual default target
.DEFAULT_GOAL := help

# Default target - show available targets
help:
	@echo "Available targets:"
	@echo "  help      - Show this help message"
	@echo "  all       - Bootstrap, format, and tidy the project"
	@echo "  bootstrap - Initialize Go module if it doesn't exist"
	@echo "  fmt       - Format Go code"
	@echo "  tidy      - Tidy Go modules"
	@echo "  build     - Build binaries for all architectures"
	@echo "  linux     - Build Linux binaries (amd64, arm64)"
	@echo "  win       - Build Windows binaries (amd64, arm64)"
	@echo "  mac       - Build macOS binaries (amd64, arm64)"
	@echo "  clean     - Clean build artifacts"

# Bootstrap, format, and tidy the project
all: bootstrap fmt tidy

# Bootstrap the project if go.mod doesn't exist
bootstrap:
	@if [ ! -f go.mod ]; then \
		echo "Bootstrapping Go module..."; \
		go mod init adviser-runner; \
	fi

# Format Go code
fmt:
	go fmt .

# Tidy Go modules
tidy:
	go mod tidy

# Build command - build for all platforms
build: linux win mac
	@echo "Building complete!"
	@mkdir -p $(BUILD_DIR)

# Build Linux binaries
linux: tidy
	@echo "Building Linux (amd64)..."
	@mkdir -p $(BUILD_DIR)
	GOOS=linux GOARCH=amd64 go build -o $(BUILD_DIR)/$(BINARY_NAME)-linux-amd64 $(SRC_DIR)
	@echo "Building Linux (arm64)..."
	GOOS=linux GOARCH=arm64 go build -o $(BUILD_DIR)/$(BINARY_NAME)-linux-arm64 $(SRC_DIR)

# Build Windows binaries
win: tidy
	@echo "Building Windows (amd64)..."
	@mkdir -p $(BUILD_DIR)
	GOOS=windows GOARCH=amd64 go build -o $(BUILD_DIR)/$(BINARY_NAME)-windows-amd64.exe $(SRC_DIR)
	@echo "Building Windows (arm64)..."
	GOOS=windows GOARCH=arm64 go build -o $(BUILD_DIR)/$(BINARY_NAME)-windows-arm64.exe $(SRC_DIR)

# Build macOS binaries
mac: tidy
	@echo "Building macOS (amd64)..."
	@mkdir -p $(BUILD_DIR)
	GOOS=darwin GOARCH=amd64 go build -o $(BUILD_DIR)/$(BINARY_NAME)-darwin-amd64 $(SRC_DIR)
	@echo "Building macOS (arm64, Apple Silicon)..."
	GOOS=darwin GOARCH=arm64 go build -o $(BUILD_DIR)/$(BINARY_NAME)-darwin-arm64 $(SRC_DIR)

# Clean build artifacts
clean:
	@echo "Cleaning..."
	@rm -rf $(BUILD_DIR)
	@rm -f adviser_runner
	@go clean