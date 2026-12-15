resource "aws_instance" "example" {
  ami           = "ami-00000000000000000"
  instance_type = "t3.micro"
  user_data     = "export AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE"
}
