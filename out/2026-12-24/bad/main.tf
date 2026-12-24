resource "google_cloudfunctions2_function_iam_member" "invoker" {
  project        = "example-project"
  location       = "us-central1"
  cloud_function = "example-function"
  role           = "roles/cloudfunctions.invoker"
  member         = "allUsers"
}
