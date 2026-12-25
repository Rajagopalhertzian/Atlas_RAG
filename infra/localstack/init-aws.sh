#!/bin/bash
# LocalStack initialization script for AtlasRAG.
# Creates AWS resources (S3 buckets, SQS queues, Step Functions, IAM roles)
# that the application needs for local development and testing.
#
# This runs automatically when LocalStack starts (mounted via docker-compose).

set -e

AWS_ENDPOINT_URL=http://localhost:4566
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=test
AWS_SECRET_ACCESS_KEY=test

export AWS_ENDPOINT_URL
export AWS_REGION
export AWS_ACCESS_KEY_ID
export AWS_SECRET_ACCESS_KEY

# Wait for LocalStack to be ready
echo "Waiting for LocalStack to be ready..."
for i in $(seq 1 30); do
    if curl -s http://localhost:4566/_localstack/health > /dev/null 2>&1; then
        echo "LocalStack is ready."
        break
    fi
    echo "Attempt $i: LocalStack not ready yet, waiting 2s..."
    sleep 2
done

# =============================================================================
# S3 Buckets
# =============================================================================
echo "Creating S3 buckets..."
awslocal s3 mb s3://atlasrag-documents-dev || true
awslocal s3 mb s3://atlasrag-documents-prod || true
awslocal s3 mb s3://atlasrag-artifacts-dev || true
awslocal s3 mb s3://atlasrag-artifacts-prod || true

# =============================================================================
# SQS Queues + DLQs
# =============================================================================
echo "Creating SQS queues and dead-letter queues..."
awslocal sqs create-queue --queue-name atlasrag-ingest-dlq-dev || true
awslocal sqs create-queue --queue-name atlasrag-ingest-dev || true
awslocal sqs create-queue --queue-name atlasrag-ingest-dlq-prod || true
awslocal sqs create-queue --queue-name atlasrag-ingest-prod || true

# =============================================================================
# IAM Roles
# =============================================================================
echo "Creating IAM roles..."
awslocal iam create-role \
    --role-name atlasrag-lambda-dev \
    --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}' || true

awslocal iam create-role \
    --role-name atlasrag-stepfunctions-dev \
    --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"states.amazonaws.com"},"Action":"sts:AssumeRole"}]}' || true

# =============================================================================
# Step Functions State Machines
# =============================================================================
echo "Creating Step Functions state machines..."
awslocal stepfunctions create-state-machine \
    --name atlasrag-ingestion-dev \
    --definition '{"Comment":"AtlasRAG ingestion pipeline","StartAt":"Parse","States":{"Parse":{"Type":"Task","Resource":"arn:aws:lambda:us-east-1:123456789012:function:atlasrag-parse-dev","End":true}}}' \
    --role-arn arn:aws:iam::123456789012:role/atlasrag-stepfunctions-dev || true

echo "LocalStack initialization complete."
