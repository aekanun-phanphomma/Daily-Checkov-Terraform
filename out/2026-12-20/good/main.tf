resource "google_container_cluster" "example" {
  name                = "example-cluster"
  location            = "us-central1-a"
  initial_node_count  = 1
  deletion_protection = false

  ip_allocation_policy {}

  private_cluster_config {
    enable_private_nodes   = true
    master_ipv4_cidr_block = "172.16.0.0/28"
  }

  master_authorized_networks_config {
    cidr_blocks {
      cidr_block   = "198.51.100.0/24" # FIX: restrict control plane to authorized CIDR
      display_name = "office"          # FIX: update display name for authorized network
    }
  }
}
