@description('Container Apps Environment name.')
param environmentName string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

@description('Log Analytics Workspace customerId (GUID).')
param workspaceCustomerId string

@secure()
@description('Log Analytics Workspace primary shared key.')
param workspaceSharedKey string

resource containerAppEnvironment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: environmentName
  location: location
  tags: tags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: workspaceCustomerId
        sharedKey: workspaceSharedKey
      }
    }
    zoneRedundant: false
  }
}

output id string = containerAppEnvironment.id
output name string = containerAppEnvironment.name
