resource "aws_db_instance" "example" {
  allocated_storage    = 20
  engine               = "mysql"
  engine_version       = "8.0"
  instance_class       = "db.t3.micro"
  username             = "admin"
  password             = "temporary-password"
  parameter_group_name = "default.mysql8.0"
  skip_final_snapshot  = true
}

resource "aws_db_snapshot" "example" {
  db_instance_identifier = aws_db_instance.example.id
  db_snapshot_identifier = "example-db-snapshot"
  shared_accounts        = [] # FIX: Remove all sharing to prevent exposure
}
