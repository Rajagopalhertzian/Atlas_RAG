# Main Terraform configuration for AtlasRAG.
#
# Modules:
#   - s3: Document and artifact storage buckets
#   - sqs: Ingestion queues + dead-letter queues
#   - stepfunctions: Ingestion state machine
#   - lambda: Ingestion and API Lambda functions
#   - cognito: User pool for authentication
#   - iam: IAM roles and policies
#   - cloudwatch: Logs, metrics, dashboards
#   - budgets: Cost controls
#   - waf: WAF WebACL for API protection

variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string
  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "Environment must be 'dev' or 'prod'."
  }
}

variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "us-east-1"
}

variable "aws_access_key_id" {
  description = "AWS access key ID"
  type        = string
  default     = "test"
}

variable "aws_secret_access_key" {
  description = "AWS secret access key"
  type        = string
  default     = "test"
  sensitive   = true
}

variable "aws_endpoint_url" {
  description = "AWS endpoint URL (LocalStack for local development)"
  type        = string
  default     = "http://localhost:4566"
}

variable "budget_amount" {
  description = "Monthly budget amount in USD"
  type        = number
  default     = 100
}

variable "budget_email" {
  description = "Email address for budget alerts"
  type        = string
  default     = "admin@example.com"
}

# =============================================================================
# Modules
# =============================================================================

module "s3" {
  source              = "./modules/s3"
  environment         = var.environment
  enable_versioning   = true
  enable_encryption   = true
}

module "sqs" {
  source             = "./modules/sqs"
  environment        = var.environment
}

module "iam" {
  source        = "./modules/iam"
  environment   = var.environment
}

module "stepfunctions" {
  source                = "./modules/stepfunctions"
  environment           = var.environment
  lambda_function_arn   = module.lambda.ingestion_function_arn
  stepfunctions_role_arn = module.iam.stepfunctions_role_arn
}

module "lambda" {
  source             = "./modules/lambda"
  environment        = var.environment
  iam_role_arn       = module.iam.lambda_role_arn
  s3_artifact_bucket = module.s3.artifacts_bucket_name
}

module "cognito" {
  source        = "./modules/cognito"
  environment   = var.environment
}

module "cloudwatch" {
  source        = "./modules/cloudwatch"
  environment   = var.environment
  alarm_email   = var.budget_email
}

module "budgets" {
  source         = "./modules/budgets"
  environment    = var.environment
  budget_amount  = var.budget_amount
  budget_email   = var.budget_email
}

module "waf" {
  source             = "./modules/waf"
  environment        = var.environment
}

# =============================================================================
# Outputs
# =============================================================================

output "environment" {
  value = var.environment
}

output "documents_bucket_name" {
  value = module.s3.documents_bucket_name
}

output "artifacts_bucket_name" {
  value = module.s3.artifacts_bucket_name
}

output "ingest_queue_url" {
  value = module.sqs.ingest_queue_url
}

output "ingest_queue_arn" {
  value = module.sqs.ingest_queue_arn
}

output "lambda_role_arn" {
  value = module.iam.lambda_role_arn
}

output "stepfunctions_role_arn" {
  value = module.iam.stepfunctions_role_arn
}

output "state_machine_arn" {
  value = module.stepfunctions.state_machine_arn
}

output "ingestion_function_arn" {
  value = module.lambda.ingestion_function_arn
}

output "api_function_arn" {
  value = module.lambda.api_function_arn
}

output "user_pool_id" {
  value = module.cognito.user_pool_id
}

output "user_pool_client_id" {
  value = module.cognito.user_pool_client_id
}

output "user_pool_issuer_url" {
  value = module.cognito.user_pool_issuer_url
}

output "log_group_name" {
  value = module.cloudwatch.log_group_name
}

output "dashboard_name" {
  value = module.cloudwatch.dashboard_name
}

output "budget_name" {
  value = module.budgets.budget_name
}

output "waf_web_acl_id" {
  value = module.waf.web_acl_id
}
