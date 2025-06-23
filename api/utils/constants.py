# Cloud Providers
CLOUD_PROVIDERS = ["aws", "azure"]

# Uploads
WORK_DIR_UPLOADS_DIR = "work_dir_uploads"

# AWS Constants
AWS_REGIONS = [
    # United States
    "us-east-1", "us-east-2", "us-west-1", "us-west-2",

    # Canada
    "ca-central-1", "ca-west-1",

    # Europe
    "eu-west-1", "eu-west-2", "eu-west-3", "eu-central-1", "eu-central-2",
    "eu-north-1", "eu-south-1", "eu-south-2",

    # EMEA (Middle East & Africa)
    "me-south-1", "me-central-1", "af-south-1",

    # Asia Pacific
    "ap-southeast-1", "ap-southeast-2", "ap-southeast-3", "ap-southeast-4",
    "ap-northeast-1", "ap-northeast-2", "ap-northeast-3",
    "ap-east-1", "ap-south-1", "ap-south-2",

    # South America
    "sa-east-1"
]

# Azure Constants
AZURE_REGIONS = [
    # United States
    "eastus", "eastus2", "westus", "westus2", "westus3",
    "centralus", "northcentralus", "southcentralus", "westcentralus",

    # Canada
    "canadacentral", "canadaeast",

    # Europe
    "northeurope", "westeurope", "uksouth", "ukwest",
    "francecentral", "francesouth", "germanywestcentral", "germanynorth",
    "norwayeast", "norwaywest", "switzerlandnorth", "switzerlandwest",
    "swedencentral", "swedensouth", "italynorth", "polandcentral",

    # EMEA (Middle East & Africa)
    "southafricanorth", "southafricawest", "uaenorth", "uaecentral",
    "qatarcentral", "israelcentral",

    # Asia Pacific
    "eastasia", "southeastasia", "japaneast", "japanwest",
    "australiaeast", "australiasoutheast", "australiacentral", "australiacentral2",
    "koreacentral", "koreasouth", "centralindia", "southindia", "westindia",
    "jioindiawest", "jioindiacentral",

    # South America
    "brazilsouth", "brazilsoutheast", "brazilus"
]

# Instance Types - TODO: get lists from AWS/Azure dynamically
AWS_INSTANCE_TYPES = [
    "t2.micro", "t2.small", "t2.medium", "t2.large",
    "t3.micro", "t3.small", "t3.medium", "t3.large",
    "m5.large", "m5.xlarge", "m5.2xlarge"
]
AZURE_INSTANCE_TYPES = [
    "Standard_B1s", "Standard_B2s", "Standard_B1ms",
    "Standard_B2ms", "Standard_D2s_v3", "Standard_D4s_v3",
    "Standard_D8s_v3"
]

# File Constants
ALLOWED_FILE_EXTENSIONS = [".zip"]
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB in bytes

# Work Directory Constants
WORK_DIR_BASE_PATH = "work_dir_uploads"
WORK_DIR_MAX_SIZE = 100 * 1024 * 1024  # 100MB in bytes

# Validation Constants
MIN_TITLE_LENGTH = 5
MIN_CONTENT_LENGTH = 10
MAX_TAG_LENGTH = 50

# API Response Messages
SUCCESS_MESSAGE = "Operation completed successfully"
ERROR_MESSAGE = "An error occurred during the operation"
INVALID_CREDENTIALS_MESSAGE = "Invalid credentials provided"
INVALID_CLOUD_PROVIDER_MESSAGE = "Invalid cloud provider specified"
INVALID_REGION_MESSAGE = "Invalid region specified"
INVALID_INSTANCE_TYPE_MESSAGE = "Invalid instance type specified"
INVALID_FILE_TYPE_MESSAGE = "Invalid file type. Only .zip files are allowed"
INVALID_FILE_SIZE_MESSAGE = "File size exceeds the maximum allowed limit"
