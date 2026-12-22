resource "aws_iam_role" "example" {
  name = "example-eks-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "eks.amazonaws.com"
      }
    }]
  })
}

resource "aws_eks_cluster" "example" {
  name     = "example-cluster"
  role_arn = aws_iam_role.example.arn

  vpc_config {
    subnet_ids          = ["subnet-12345678", "subnet-87654321"]
    public_access_cidrs = ["10.0.0.0/16"] # FIX: Restrict public access CIDR range
  }
}
