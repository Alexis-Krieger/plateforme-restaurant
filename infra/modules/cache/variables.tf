variable "project_name" {
  type = string
}

variable "subnet_ids" {
  description = "IDs des sous-réseaux privés"
  type        = list(string)
}

variable "security_group_id" {
  description = "ID du security group du cache"
  type        = string
}
