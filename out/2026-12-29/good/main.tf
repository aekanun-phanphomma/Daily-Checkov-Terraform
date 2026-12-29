resource "google_pubsub_topic" "example" {
  name = "example-topic"
}

resource "google_pubsub_topic_iam_member" "example" {
  topic  = google_pubsub_topic.example.name
  role   = "roles/pubsub.publisher"
  member = "user:developer@example.com" # FIX: Remove public principal access
}
