resource "azurerm_linux_web_app" "example" {
  name                = "example-app"
  resource_group_name = "example-rg"
  location            = "westeurope"
  service_plan_id     = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/example-rg/providers/Microsoft.Web/serverFarms/example-plan"

  site_config {}

  public_network_access_enabled = false # FIX: disable public network access
}
