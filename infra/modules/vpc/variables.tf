variable "project_name" {
  description = "Nom du projet (utilisé pour les tags)"
  type        = string
}

variable "vpc_cidr" {
  description = "CIDR du VPC"
  type        = string
  default     = "10.0.0.0/16"
}
