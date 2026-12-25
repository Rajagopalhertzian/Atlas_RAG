# Prod environment variables for AtlasRAG Terraform.

environment         = "prod"
aws_region          = "us-east-1"
# aws_access_key_id and aws_secret_access_key must be set via environment variables
# or AWS profile — do not commit real credentials here.
aws_endpoint_url    = ""

budget_amount       = 500
budget_email        = "ops-admin@example.com"
