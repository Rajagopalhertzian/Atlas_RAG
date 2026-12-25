# Terraform module: Lambda functions for AtlasRAG

variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string
}

variable "function_name_prefix" {
  description = "Prefix for Lambda function names"
  type        = string
  default     = "atlasrag"
}

variable "s3_artifact_bucket" {
  description = "S3 bucket containing Lambda deployment packages"
  type        = string
}

variable "iam_role_arn" {
  description = "ARN of the IAM role for Lambda execution"
  type        = string
}

variable "handler" {
  description = "Lambda handler"
  type        = string
  default     = "atlasrag.api.lambda_handler"
}

variable "runtime" {
  description = "Lambda runtime"
  type        = string
  default     = "python3.12"
}

variable "timeout" {
  description = "Lambda timeout in seconds"
  type        = number
  default     = 30
}

variable "memory_size" {
  description = "Lambda memory size in MB"
  type        = number
  default     = 512
}

# Ingestion Lambda function
resource "aws_lambda_function" "ingestion" {
  function_name = "${var.function_name_prefix}-ingestion-${var.environment}"
  role          = var.iam_role_arn
  runtime       = var.runtime
  handler       = var.handler
  timeout       = var.timeout
  memory_size   = var.memory_size

  package_type = "Zip"

  s3_bucket = var.s3_artifact_bucket
  s3_key    = "atlasrag-ingestion-${var.environment}.zip"

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

# API Lambda function
resource "aws_lambda_function" "api" {
  function_name = "${var.function_name_prefix}-api-${var.environment}"
  role          = var.iam_role_arn
  runtime       = var.runtime
  handler       = "atlasrag.api.lambda_handler"
  timeout       = 30
  memory_size   = 512

  package_type = "Zip"

  s3_bucket = var.s3_artifact_bucket
  s3_key    = "atlasrag-api-${var.environment}.zip"

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

# Outputs
output "ingestion_function_arn" {
  value       = aws_lambda_function.ingestion.arn
  description = "ARN of the ingestion Lambda function"
}

output "ingestion_function_name" {
  value       = aws_lambda_function.ingestion.function_name
  description = "Name of the ingestion Lambda function"
}

output "api_function_arn" {
  value       = aws_lambda_function.api.arn
  description = "ARN of the API Lambda function"
}

output "api_function_name" {
  value       = aws_lambda_function.api.function_name
  description = "Name of the API Lambda function"
}
