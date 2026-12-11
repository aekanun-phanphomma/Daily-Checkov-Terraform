resource "aws_iam_policy" "example" {
  name = "example-privilege-escalation-policy"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "iam:GetPolicyVersion" # FIX: Use read-only action instead of CreatePolicyVersion
        Resource = "*"
      }
    ]
  })
}
