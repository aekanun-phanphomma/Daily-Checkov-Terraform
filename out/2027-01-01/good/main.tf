resource "google_sql_database_instance" "example" {
  name                = "example-database"
  database_version    = "POSTGRES_15"
  region              = "us-central1"
  deletion_protection = false

  settings {
    tier = "db-f1-micro"
    ip_configuration {
      authorized_networks {
        value = "10.0.0.0/16" # FIX: restrict authorized networks to trusted range
      }
    }
  }
}
