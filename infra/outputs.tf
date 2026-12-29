output "vpc_id" {
  description = "ID du VPC"
  value       = module.vpc.vpc_id
}

output "rds_endpoint" {
  description = "Endpoint PostgreSQL RDS"
  value       = module.database.endpoint
}

output "redis_endpoint" {
  description = "Endpoint Redis ElastiCache"
  value       = module.cache.endpoint
}

output "ecr_repository_url" {
  description = "URL du repository ECR"
  value       = aws_ecr_repository.api.repository_url
}

output "alb_dns" {
  description = "DNS public du load balancer"
  value       = aws_lb.main.dns_name
}
