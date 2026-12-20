variable "aws_region" {
  description = "AWS region for CodeDNA production infrastructure"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Deployment environment name"
  type        = string
  default     = "prod"
}

variable "vpc_cidr" {
  description = "VPC CIDR block"
  type        = string
  default     = "10.20.0.0/16"
}

variable "availability_zones" {
  description = "Two availability zones for high availability"
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]
}

variable "api_domain_name" {
  description = "API custom domain (e.g. api.codedna.example.com)"
  type        = string
}

variable "app_domain_name" {
  description = "Dashboard custom domain (e.g. app.codedna.example.com)"
  type        = string
}

variable "alb_acm_certificate_arn" {
  description = "ACM certificate ARN in target region for ALB HTTPS listener"
  type        = string
}

variable "cloudfront_acm_certificate_arn" {
  description = "ACM certificate ARN in us-east-1 for CloudFront HTTPS"
  type        = string
}

variable "backend_image" {
  description = "ECR image URI for CodeDNA FastAPI gateway"
  type        = string
}

variable "db_instance_class" {
  description = "RDS PostgreSQL instance class"
  type        = string
  default     = "db.t4g.micro"
}

variable "db_name" {
  description = "PostgreSQL database name"
  type        = string
  default     = "codedna"
}

variable "db_username" {
  description = "PostgreSQL master username"
  type        = string
  default     = "codedna"
}

variable "secrets_manager_arn" {
  description = "ARN of AWS Secrets Manager secret containing DATABASE_URL and CODEDNA_ADMIN_KEYS"
  type        = string
}
