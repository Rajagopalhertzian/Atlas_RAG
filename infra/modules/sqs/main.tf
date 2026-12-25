# Terraform module: SQS queues + DLQs for AtlasRAG ingestion pipeline

variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string
}

variable "queue_name_prefix" {
  description = "Prefix for queue names"
  type        = string
  default     = "atlasrag"
}

# Dead-letter queue for failed ingestion messages
resource "aws_sqs_queue" "ingest_dlq" {
  name = "${var.queue_name_prefix}-ingest-dlq-${var.environment}"

  message_retention_seconds = 1209600 # 14 days

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

# Main ingestion queue
resource "aws_sqs_queue" "ingest" {
  name = "${var.queue_name_prefix}-ingest-${var.environment}"

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.ingest_dlq.arn
    maxReceiveCount     = 5
  })

  message_retention_seconds = 86400 # 1 day
  visibility_timeout_seconds = 300  # 5 minutes

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

# Outputs
output "ingest_queue_url" {
  value       = aws_sqs_queue.ingest.id
  description = "URL of the ingestion SQS queue"
}

output "ingest_queue_arn" {
  value       = aws_sqs_queue.ingest.arn
  description = "ARN of the ingestion SQS queue"
}

output "ingest_dlq_url" {
  value       = aws_sqs_queue.ingest_dlq.id
  description = "URL of the ingestion DLQ SQS queue"
}

output "ingest_dlq_arn" {
  value       = aws_sqs_queue.ingest_dlq.arn
  description = "ARN of the ingestion DLQ SQS queue"
}
