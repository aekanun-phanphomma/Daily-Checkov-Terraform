resource "azurerm_resource_group" "example" {
  name     = "example-resources"
  location = "West Europe"
}

resource "azurerm_container_registry" "example" {
  name                          = "exampleacr12345"
  resource_group_name           = azurerm_resource_group.example.name
  location                      = azurerm_resource_group.example.location
  sku                           = "Premium"
  admin_enabled                 = false # FIX: disable ACR admin account
  public_network_access_enabled = false
}
