resource "aws_secretsmanager_secret" "db_password" {
  name                    = "resto/db-password"
  recovery_window_in_days = 0

  tags = {
    Name = "resto-db-password"
  }
}

resource "aws_secretsmanager_secret_version" "db_password" {
  secret_id     = aws_secretsmanager_secret.db_password.id
  secret_string = var.db_password
}
