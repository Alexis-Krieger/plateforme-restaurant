variable "db_password" {
  description = "Mot de passe PostgreSQL RDS"
  type        = string
  sensitive   = true
}

variable "alert_email" {
  type = string
}