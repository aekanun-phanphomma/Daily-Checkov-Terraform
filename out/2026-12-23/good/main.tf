resource "azurerm_redis_cache" "example" {
  name                          = "example-redis"
  location                      = "eastus"
  resource_group_name           = "example-resources"
  capacity                      = 1
  family                        = "C"
  sku_name                      = "Standard"
  public_network_access_enabled = false # FIX: disable public network access
}
