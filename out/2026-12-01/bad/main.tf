resource "google_compute_firewall" "bad_firewall" {
  name    = "example-firewall"
  network = "default"
  allow {
    protocol = "tcp"
    ports    = ["80"]
  }
  source_ranges = ["0.0.0.0/0"]
}
