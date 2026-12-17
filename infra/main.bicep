targetScope = 'subscription'

@description('Azure region for all resources (must comply with subscription allowed regions policy).')
param location string = 'germanywestcentral'

@description('Resource group name from prepare-plan.json.')
param resourceGroupName string = 'rg-discord-music-bot-prod-fc6c'

@description('Log Analytics Workspace name from prepare-plan.json.')
param logAnalyticsWorkspaceName string = 'log-discord-music-bot-prod-fc6c'

@description('Container Apps Environment name from prepare-plan.json.')
param containerAppEnvName string = 'cae-discord-music-bot-prod-fc6c'

@description('Container App name from prepare-plan.json.')
param containerAppName string = 'ca-discord-music-bot-prod-fc6c'

@description('Environment prefix used for tagging.')
param environmentName string = 'discord-music-bot-prod-fc6c'

@description('AppOnboard session ID for tagging.')
param sessionId string = 'fc6c729f-462e-40d9-ac47-5715a0adebec'

@description('User display name for deployed-by tag.')
param deployedBy string = 'Pablo Viniegra Picazo'

@description('Deployment creation timestamp in UTC ISO-8601 format.')
param createdAt string = '2026-12-16T23:55:00Z'

@description('Container image to deploy (placeholder on Phase 1, ghcr.io image on Phase 2).')
param containerImage string = 'mcr.microsoft.com/azuredocs/containerapps-helloworld:latest'

@description('Minimum number of replicas (0 = stopped / $0 cost, 1 = running).')
@minValue(0)
@maxValue(1)
param minReplicas int = 0

@description('Maximum number of replicas (Discord bots must run a single instance).')
@minValue(1)
@maxValue(1)
param maxReplicas int = 1

@description('GitHub Container Registry username for pulling private images.')
param ghcrUsername string = ''

@secure()
@description('GitHub Personal Access Token (read:packages) for pulling private GHCR images.')
param ghcrToken string = ''

@secure()
@description('Discord Bot Token injected as a Container App secret.')
param discordToken string = ''

@secure()
@description('Optional base64-encoded Netscape cookies.txt for YouTube authentication on cloud IPs.')
param youtubeCookies string = ''

var commonTags = {
  'app-onboard-skill': 'true'
  'app-onboard-session-id': sessionId
  'created-at': createdAt
  environment: environmentName
  'deployed-by': deployedBy
}

resource rg 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: resourceGroupName
  location: location
  tags: commonTags
}

module logAnalytics './modules/log-analytics.bicep' = {
  name: 'deploy-log-analytics'
  scope: rg
  params: {
    workspaceName: logAnalyticsWorkspaceName
    location: location
    tags: commonTags
  }
}

module containerAppEnv './modules/container-app-env.bicep' = {
  name: 'deploy-container-app-env'
  scope: rg
  params: {
    environmentName: containerAppEnvName
    location: location
    tags: commonTags
    workspaceCustomerId: logAnalytics.outputs.customerId
    workspaceSharedKey: logAnalytics.outputs.sharedKey
  }
}

module containerApp './modules/container-app.bicep' = {
  name: 'deploy-container-app'
  scope: rg
  params: {
    containerAppName: containerAppName
    location: location
    tags: commonTags
    managedEnvironmentId: containerAppEnv.outputs.id
    containerImage: containerImage
    minReplicas: minReplicas
    maxReplicas: maxReplicas
    ghcrUsername: ghcrUsername
    ghcrToken: ghcrToken
    discordToken: discordToken
    youtubeCookies: youtubeCookies
  }
}

output resourceGroupName string = rg.name
output logAnalyticsWorkspaceName string = logAnalytics.outputs.name
output containerAppEnvironmentName string = containerAppEnv.outputs.name
output containerAppName string = containerApp.outputs.name
