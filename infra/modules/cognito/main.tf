# Terraform module: Cognito User Pool for AtlasRAG authentication

variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string
}

variable "user_pool_name_prefix" {
  description = "Prefix for Cognito user pool names"
  type        = string
  default     = "atlasrag"
}

# Cognito User Pool
resource "aws_cognito_user_pool" "atlasrag" {
  name         = "${var.user_pool_name_prefix}-${var.environment}"
  alias_attributes = ["email"]

  username_attributes = ["email"]

  auto_verified_attributes = ["email"]

  schema {
    name     = "email"
    required = true
    type     = "string"
  }

  schema {
    name     = "given_name"
    required = false
    type     = "string"
  }

  schema {
    name     = "family_name"
    required = false
    type     = "string"
  }

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

# Cognito User Pool Client (for app authentication)
resource "aws_cognito_user_pool_client" "atlasrag_app" {
  name         = "${var.user_pool_name_prefix}-app-${var.environment}"
  user_pool_id = aws_cognito_user_pool.atlasrag.id

  explicit_auth_flows = [
    "ALLOW_USER_PASSWORD_AUTH",
    "ALLOW_REFRESH_TOKEN_AUTH",
  ]

  supported_identity_providers = ["COGNITO"]

  prevent_user_existence_errors = "ENABLED"

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

# Outputs
output "user_pool_id" {
  value       = aws_cognito_user_pool.atlasrag.id
  description = "ID of the Cognito User Pool"
}

output "user_pool_arn" {
  value       = aws_cognito_user_pool.atlasrag.arn
  description = "ARN of the Cognito User Pool"
}

output "user_pool_client_id" {
  value       = aws_cognito_user_pool_client.atlasrag_app.id
  description = "Client ID of the Cognito User Pool App Client"
}

output "user_pool_client_secret" {
  value       = aws_cognito_user_pool_client.atlasrag_app.client_secret
  description = "Client secret of the Cognito User Pool App Client"
  sensitive   = true
}

output "user_pool_issuer_url" {
  value       = "https://cognito-idp.us-east-1.amazonaws.com/${aws_cognito_user_pool.atlasrag.id}"
  description = "OIDC issuer URL for the Cognito User Pool"
}
