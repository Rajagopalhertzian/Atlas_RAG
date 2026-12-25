# Terraform module: Step Functions state machine for AtlasRAG ingestion

variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string
}

variable "lambda_function_arn" {
  description = "ARN of the Lambda function for ingestion processing"
  type        = string
}

variable "stepfunctions_role_arn" {
  description = "ARN of the IAM role for Step Functions execution"
  type        = string
}

# Ingestion state machine
resource "aws_sfn_state_machine" "ingestion" {
  name     = "atlasrag-ingestion-${var.environment}"
  role_arn = var.stepfunctions_role_arn

  definition = jsonencode({
    Comment = "AtlasRAG ingestion pipeline"
    StartAt = "ParseDocument"
    States = {
      ParseDocument = {
        Type       = "Task"
        Resource   = var.lambda_function_arn
        End        = true
      }
    }
  })

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

# Outputs
output "state_machine_arn" {
  value       = aws_sfn_state_machine.ingestion.arn
  description = "ARN of the ingestion Step Functions state machine"
}

output "state_machine_name" {
  value       = aws_sfn_state_machine.ingestion.name
  description = "Name of the ingestion Step Functions state machine"
}
