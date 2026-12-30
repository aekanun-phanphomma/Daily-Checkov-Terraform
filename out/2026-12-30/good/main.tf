resource "aws_lambda_function_url" "example" {
  function_name      = "example-func"
  authorization_type = "AWS_IAM" # FIX: require IAM authentication for function invocations
}
