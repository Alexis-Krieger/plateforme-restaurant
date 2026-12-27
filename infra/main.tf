provider "aws" {
  region = "eu-north-1"
}

module "vpc" {
  source       = "./modules/vpc"
  project_name = "resto"
}

module "database" {
  source            = "./modules/database"
  project_name      = "resto"
  subnet_ids        = module.vpc.private_subnet_ids
  security_group_id = aws_security_group.database.id
  db_password       = var.db_password
}

module "cache" {
  source            = "./modules/cache"
  project_name      = "resto"
  subnet_ids        = module.vpc.private_subnet_ids
  security_group_id = aws_security_group.cache.id
}
