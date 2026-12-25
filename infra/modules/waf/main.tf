# Terraform module: WAF rules for AtlasRAG API protection

variable "environment" {
  description = "Deployment environment (dev or prod)"
  type        = string
}

variable "web_acl_name_prefix" {
  description = "Prefix for WAF WebACL names"
  type        = string
  default     = "atlasrag"
}

# WAF WebACL for API protection
resource "aws_wafv2_web_acl" "atlasrag_api" {
  name        = "${var.web_acl_name_prefix}-api-${var.environment}"
  description = "WAF WebACL for AtlasRAG API"
  scope       = "REGIONAL"

  default_action {
    allow {}
  }

  rule {
    name     = "AWSManagedRulesCommonRuleSet"
    priority = 1

    override_action {
      none {}
    }

    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesCommonRuleSet"
        vendor_name = "AWS"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "CommonRuleSetMetric"
      sampled_requests_enabled   = true
    }
  }

  rule {
    name     = "RateLimitRule"
    priority = 2

    action {
      block {}
    }

    statement {
      rate_based_statement {
        limit        = 100
        aggregate_key_type = "IP"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "RateLimitMetric"
      sampled_requests_enabled   = true
    }
  }

  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = "AtlasRAGWebACL"
    sampled_requests_enabled   = true
  }

  tags = {
    Environment = var.environment
    ManagedBy   = "terraform"
    Project     = "atlasrag"
  }
}

# Outputs
output "web_acl_id" {
  value       = aws_wafv2_web_acl.atlasrag_api.id
  description = "ID of the WAF WebACL"
}

output "web_acl_arn" {
  value       = aws_wafv2_web_acl.atlasrag_api.arn
  description = "ARN of the WAF WebACL"
}
