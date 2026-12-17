resource "azurerm_mssql_firewall_rule" "example" {
  name             = "allow_all"
  server_id        = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/example-rg/providers/Microsoft.Sql/servers/example-sql"
  start_ip_address = "10.0.0.1" # FIX: limit start IP to trusted address
  end_ip_address   = "10.0.0.1" # FIX: limit end IP to trusted address
}
