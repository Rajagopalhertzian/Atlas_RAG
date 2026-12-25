# Terraform module: CloudWatch Budgets for AtlasRAG cost controls

variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string
}

variable "budget_amount" {
  description = "Monthly budget amount in USD"
  type        = number
}

variable "budget_email" {
  description = "Email address for budget alerts"
  type        = string
}

# CloudWatch budget
resource "aws_budgets_budget" "atlasrag" {
  name          = "atlasrag-${var.environment}-budget"
  budget_type   = "COST"
  limit_amount  = var.budget_amount
  limit_unit    = "USD"
  time_unit     = "MONTHLY"

  cost_filters = {
    Service = [
      "Amazon Elastic Compute Cloud - Compute",
      "Amazon Simple Storage Service",
      "AWS Lambda",
      "Amazon Simple Queue Service",
      "Amazon Cognito",
      "Amazon CloudWatch",
    ]
  }

  notification {
    comparison_operator = "GREATER_THAN"
    threshold           = 80
    threshold_type      = "PERCENTAGE"
    notification_type   = "ACTUAL"

    subscriber_email_addresses = [var.budget_email]
  }

  notification {
    comparison_operator = "GREATER_THAN"
    threshold           = 100
    threshold_type      = "PERCENTAGE"
    notification_type   = "ACTUAL"

    subscriber_email_addresses = [var.budget_email]
  }

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

# Outputs
output "budget_name" {
  value       = aws_budgets_budget.atlasrag.name
  description = "Name of the CloudWatch budget"
}
