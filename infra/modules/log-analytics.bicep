@description('Log Analytics Workspace name.')
param workspaceName string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

resource logAnalyticsWorkspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: workspaceName
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
    // Daily ingestion cap (GB) so runaway logs cannot drain the subscription credit
    workspaceCapping: {
      dailyQuotaGb: json('0.1')
    }
    features: {
      enableLogAccessUsingOnlyResourcePermissions: true
    }
  }
}

output id string = logAnalyticsWorkspace.id
output name string = logAnalyticsWorkspace.name
output customerId string = logAnalyticsWorkspace.properties.customerId
@secure()
output sharedKey string = logAnalyticsWorkspace.listKeys().primarySharedKey
