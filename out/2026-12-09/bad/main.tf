resource "google_bigquery_dataset" "example" {
  dataset_id = "example_dataset"

  access {
    role          = "READER"
    special_group = "allUsers"
  }
}
