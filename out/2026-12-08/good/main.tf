resource "azurerm_resource_group" "example" {
  name     = "example-resources"
  location = "eastus"
}

resource "azurerm_mssql_server" "example" {
  name                          = "example-sqlserver"
  resource_group_name           = azurerm_resource_group.example.name
  location                      = azurerm_resource_group.example.location
  version                       = "12.0"
  administrator_login           = "sqladminuser"
  administrator_login_password  = "Password1234!"
  public_network_access_enabled = false # FIX: disable public network access
}
