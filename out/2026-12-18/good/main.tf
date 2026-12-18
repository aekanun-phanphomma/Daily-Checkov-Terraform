data "aws_iam_policy_document" "example" {
  statement {
    actions   = ["s3:GetObject"]                  # FIX: scope actions to specific API calls
    resources = ["arn:aws:s3:::example-bucket/*"] # FIX: scope resources to specific ARNs
  }
}
