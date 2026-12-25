# Terraform provider configuration for AtlasRAG.
#
# Targets LocalStack by default for local development.
# To deploy to real AWS, set AWS_PROFILE or environment variables
# and remove the `endpoints` block.

terraform {
  required_version = ">= 1.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region     = var.aws_region
  access_key = var.aws_access_key_id
  secret_key = var.aws_secret_access_key

  # LocalStack endpoint overrides for local development
  endpoints {
    s3             = var.aws_endpoint_url
    sqs            = var.aws_endpoint_url
    stepfunctions  = var.aws_endpoint_url
    lambda         = var.aws_endpoint_url
    cognito-idp    = var.aws_endpoint_url
    iam            = var.aws_endpoint_url
    cloudwatch     = var.aws_endpoint_url
    budgets        = var.aws_endpoint_url
    wafv2          = var.aws_endpoint_url
  }

  # Skip credential validation for LocalStack
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_region_validation      = true
  skip_requesting_account_id  = true
}
