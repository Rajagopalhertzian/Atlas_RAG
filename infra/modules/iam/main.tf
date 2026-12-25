# Terraform module: IAM roles and policies for AtlasRAG

variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string
}

variable "role_name_prefix" {
  description = "Prefix for IAM role names"
  type        = string
  default     = "atlasrag"
}

# Lambda execution role
resource "aws_iam_role" "lambda_execution" {
  name = "${var.role_name_prefix}-lambda-${var.environment}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
        Action    = "sts:AssumeRole"
      }
    ]
  })

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

# Step Functions execution role
resource "aws_iam_role" "stepfunctions_execution" {
  name = "${var.role_name_prefix}-stepfunctions-${var.environment}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = {
          Service = "states.amazonaws.com"
        }
        Action    = "sts:AssumeRole"
      }
    ]
  })

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

# Lambda execution policy: S3, SQS, CloudWatch Logs
resource "aws_iam_policy" "lambda_execution" {
  name        = "${var.role_name_prefix}-lambda-policy-${var.environment}"
  description = "Policy for AtlasRAG Lambda execution role"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:DeleteObject",
        ]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = [
          "sqs:SendMessage",
          "sqs:ReceiveMessage",
          "sqs:DeleteMessage",
          "sqs:GetQueueAttributes",
        ]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents",
        ]
        Resource = "*"
      },
    ]
  })
}

# Step Functions execution policy
resource "aws_iam_policy" "stepfunctions_execution" {
  name        = "${var.role_name_prefix}-stepfunctions-policy-${var.environment}"
  description = "Policy for AtlasRAG Step Functions execution role"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = [
          "lambda:InvokeFunction",
        ]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents",
        ]
        Resource = "*"
      },
    ]
  })
}

# Role policy attachments
resource "aws_iam_role_policy_attachment" "lambda_execution" {
  role       = aws_iam_role.lambda_execution.name
  policy_arn = aws_iam_policy.lambda_execution.arn
}

resource "aws_iam_role_policy_attachment" "stepfunctions_execution" {
  role       = aws_iam_role.stepfunctions_execution.name
  policy_arn = aws_iam_policy.stepfunctions_execution.arn
}

# Outputs
output "lambda_role_arn" {
  value       = aws_iam_role.lambda_execution.arn
  description = "ARN of the Lambda execution IAM role"
}

output "lambda_role_name" {
  value       = aws_iam_role.lambda_execution.name
  description = "Name of the Lambda execution IAM role"
}

output "stepfunctions_role_arn" {
  value       = aws_iam_role.stepfunctions_execution.arn
  description = "ARN of the Step Functions execution IAM role"
}

output "stepfunctions_role_name" {
  value       = aws_iam_role.stepfunctions_execution.name
  description = "Name of the Step Functions execution IAM role"
}
