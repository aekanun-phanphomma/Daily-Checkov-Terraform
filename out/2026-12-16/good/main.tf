resource "aws_instance" "example" {
  ami           = "ami-00000000000000000"
  instance_type = "t3.micro"
  user_data     = "echo initializing instance" # FIX: remove hardcoded credentials from user data
}
