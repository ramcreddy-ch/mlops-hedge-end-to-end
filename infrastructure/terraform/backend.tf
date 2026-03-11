# ──────────────────────────────────────────────────────────────
# Remote State Backend (S3 + DynamoDB)
# ──────────────────────────────────────────────────────────────

terraform {
  backend "s3" {
    bucket         = "mlops-platform-terraform-state"
    key            = "infrastructure/terraform.tfstate"
    region         = "us-east-1"
    encrypt        = true
    dynamodb_table = "mlops-platform-terraform-locks"
  }
}
