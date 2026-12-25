# Terraform module: S3 buckets for AtlasRAG document storage
# Supports both dev and prod environments via variable inputs.

variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string
}

variable "bucket_name_prefix" {
  description = "Prefix for bucket names"
  type        = string
  default     = "atlasrag"
}

variable "enable_versioning" {
  description = "Enable S3 versioning"
  type        = bool
  default     = true
}

variable "enable_encryption" {
  description = "Enable S3 default encryption"
  type        = bool
  default     = true
}

# Documents bucket - stores uploaded documents
resource "aws_s3_bucket" "documents" {
  bucket = "${var.bucket_name_prefix}-documents-${var.environment}"

  versioning {
    enabled = var.enable_versioning
  }

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

resource "aws_s3_bucket_encryption" "documents" {
  bucket = aws_s3_bucket.documents.id

  server_side_encryption_configuration {
    rule {
      apply_server_side_encryption_by_default {
        sse_algorithm = "AES256"
      }
    }
  }
}

# Artifacts bucket - stores build artifacts, Lambda packages
resource "aws_s3_bucket" "artifacts" {
  bucket = "${var.bucket_name_prefix}-artifacts-${var.environment}"

  versioning {
    enabled = var.enable_versioning
  }

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

resource "aws_s3_bucket_encryption" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id

  server_side_encryption_configuration {
    rule {
      apply_server_side_encryption_by_default {
        sse_algorithm = "AES256"
      }
    }
  }
}

# Outputs
output "documents_bucket_name" {
  value       = aws_s3_bucket.documents.id
  description = "Name of the documents S3 bucket"
}

output "artifacts_bucket_name" {
  value       = aws_s3_bucket.artifacts.id
  description = "Name of the artifacts S3 bucket"
}

output "documents_bucket_arn" {
  value       = aws_s3_bucket.documents.arn
  description = "ARN of the documents S3 bucket"
}

output "artifacts_bucket_arn" {
  value       = aws_s3_bucket.artifacts.arn
  description = "ARN of the artifacts S3 bucket"
}
