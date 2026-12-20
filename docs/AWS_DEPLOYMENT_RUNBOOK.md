# CodeDNA — AWS Deployment Runbook

**Note:** Infrastructure in `infra/terraform/` is prepared for review and **has not been deployed**.

## 1. Prerequisites
- AWS Account with IAM permissions for VPC, ECS, RDS, ALB, S3, CloudFront, Secrets Manager, and ACM.
- Terraform `>= 1.6.0` and AWS CLI v2.
- ACM certificates issued for `api.<domain>` (target region) and `app.<domain>` (`us-east-1` for CloudFront).
- AWS Secrets Manager secret containing JSON keys `DATABASE_URL` and `CODEDNA_ADMIN_KEYS`.

## 2. Build & Push Backend Image to ECR
```powershell
docker build -t <ACCOUNT_ID>.dkr.ecr.<REGION>.amazonaws.com/codedna-gateway:<TAG> ./backend
docker push <ACCOUNT_ID>.dkr.ecr.<REGION>.amazonaws.com/codedna-gateway:<TAG>
```

## 3. Provision Infrastructure (Terraform)
```powershell
cd infra/terraform
terraform init
terraform plan -var="api_domain_name=api.<domain>" -var="app_domain_name=app.<domain>" ...
# Review plan carefully, then:
terraform apply
```

## 4. Run Database Migrations
Run a one-off ECS Fargate task overriding the command to `alembic upgrade head` before routing traffic to new application tasks.

## 5. Deploy Frontend to S3 & CloudFront
```powershell
cd frontend/dashboard
$env:VITE_CODEDNA_API_URL = "https://api.<domain>"
npm ci && npm run build
aws s3 sync dist/ s3://codedna-prod-dashboard-assets --delete
aws cloudfront create-invalidation --distribution-id <DIST_ID> --paths "/*"
```

## 6. Rollback Procedure
- **Backend:** Update ECS service to the previous task definition revision (`aws ecs update-service --force-new-deployment`).
- **Database:** Avoid destructive downgrades in production; roll forward with a corrective Alembic migration or restore from RDS automated snapshot.
- **Frontend:** Re-sync previous build artifact to S3 and invalidate CloudFront.
