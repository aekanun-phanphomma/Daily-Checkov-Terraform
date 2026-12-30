resource "aws_lambda_function_url" "example" {
  function_name      = "example-func"
  authorization_type = "NONE"
}
