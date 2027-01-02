resource "aws_instance" "example" {
  ami                         = "ami-0c55b159cbfafe1f0"
  instance_type               = "t3.micro"
  associate_public_ip_address = false # FIX: disable public IP assignment on instance
}
