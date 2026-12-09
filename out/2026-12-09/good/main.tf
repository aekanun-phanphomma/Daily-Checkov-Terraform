resource "google_bigquery_dataset" "example" {
  dataset_id = "example_dataset"

  access {
    role          = "READER"
    user_by_email = "analyst@example.com" # FIX: replace public access with specific user
  }
}
