resource "google_compute_firewall" "bad_firewall" {
  name    = "example-firewall"
  network = "default"
  allow {
    protocol = "tcp"
    ports    = ["80"]
  }
  source_ranges = ["192.0.2.0/24"] # FIX: Restrict source range to trusted IPs
}
