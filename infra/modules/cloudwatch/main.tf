# Terraform module: CloudWatch logs, metrics, dashboards, and alarms

variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string
}

variable "alarm_email" {
  description = "Email address for CloudWatch alarm notifications"
  type        = string
}

# Log group for Lambda functions
resource "aws_cloudwatch_log_group" "atlasrag_lambda" {
  name              = "/aws/lambda/atlasrag-${var.environment}"
  retention_in_days = 30

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

# CloudWatch Dashboard
resource "aws_cloudwatch_dashboard" "atlasrag" {
  dashboard_name = "atlasrag-${var.environment}"

  dashboard_body = jsonencode({
    widgets = [
      {
        type   = "metric"
        width  = 12
        height = 6
        properties = {
          metrics = [
            ["AWS/Lambda", "Invocations", "FunctionName", "atlasrag-ingestion-${var.environment}"],
            ["AWS/Lambda", "Errors", "FunctionName", "atlasrag-ingestion-${var.environment}"],
            ["AWS/Lambda", "Duration", "FunctionName", "atlasrag-ingestion-${var.environment}"],
          ]
          period = 300
          stat   = "Average"
          region = "us-east-1"
          title  = "Lambda Metrics"
        }
      },
      {
        type   = "metric"
        width  = 12
        height = 6
        properties = {
          metrics = [
            ["AWS/SQS", "ApproximateNumberOfMessagesVisible", "QueueName", "atlasrag-ingest-${var.environment}"],
            ["AWS/SQS", "ApproximateAgeOfOldestMessage", "QueueName", "atlasrag-ingest-${var.environment}"],
          ]
          period = 300
          stat   = "Average"
          region = "us-east-1"
          title  = "SQS Metrics"
        }
      },
    ]
  })

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

# Outputs
output "log_group_name" {
  value       = aws_cloudwatch_log_group.atlasrag_lambda.name
  description = "Name of the CloudWatch log group for Lambda functions"
}

output "dashboard_name" {
  value       = aws_cloudwatch_dashboard.atlasrag.name
  description = "Name of the CloudWatch dashboard"
}
