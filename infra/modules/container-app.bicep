@description('Container App name.')
param containerAppName string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

@description('Resource ID of the Container Apps Managed Environment.')
param managedEnvironmentId string

@description('Container image to deploy.')
param containerImage string = 'mcr.microsoft.com/azuredocs/containerapps-helloworld:latest'

@description('Minimum number of replicas (0 = stopped, 1 = running).')
@minValue(0)
@maxValue(1)
param minReplicas int = 1

@description('Maximum number of replicas.')
@minValue(1)
@maxValue(1)
param maxReplicas int = 1

@description('GitHub Container Registry username.')
param ghcrUsername string = ''

@secure()
@description('GitHub Container Registry pull token (read:packages).')
param ghcrToken string = ''

@secure()
@description('Discord bot authentication token.')
param discordToken string = ''

@secure()
@description('Optional base64-encoded Netscape cookies.txt for YouTube authentication.')
param youtubeCookies string = ''

var isPlaceholder = containerImage == 'mcr.microsoft.com/azuredocs/containerapps-helloworld:latest'
var useGhcrAuth = !isPlaceholder && !empty(ghcrUsername) && !empty(ghcrToken)
var hasDiscordToken = !empty(discordToken)
var hasYoutubeCookies = !empty(youtubeCookies)

var ghcrSecrets = useGhcrAuth
  ? [
      {
        name: 'ghcr-token'
        value: ghcrToken
      }
    ]
  : []

var discordSecrets = hasDiscordToken
  ? [
      {
        name: 'discord-token'
        value: discordToken
      }
    ]
  : []

var youtubeCookieSecrets = hasYoutubeCookies
  ? [
      {
        name: 'youtube-cookies'
        value: youtubeCookies
      }
    ]
  : []

var registries = useGhcrAuth
  ? [
      {
        server: 'ghcr.io'
        username: ghcrUsername
        passwordSecretRef: 'ghcr-token'
      }
    ]
  : []

var secretEnvVars = concat(
  hasDiscordToken
    ? [
        {
          name: 'DISCORD_TOKEN'
          secretRef: 'discord-token'
        }
      ]
    : [],
  hasYoutubeCookies
    ? [
        {
          name: 'YOUTUBE_COOKIES'
          secretRef: 'youtube-cookies'
        }
      ]
    : []
)

resource containerApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: containerAppName
  location: location
  tags: tags
  properties: {
    managedEnvironmentId: managedEnvironmentId
    configuration: {
      activeRevisionsMode: 'Single'
      registries: registries
      secrets: concat(ghcrSecrets, discordSecrets, youtubeCookieSecrets)
    }
    template: {
      containers: [
        {
          name: 'discord-music-bot'
          image: containerImage
          resources: {
            cpu: json('0.25')
            memory: '0.5Gi'
          }
          env: concat(
            [
              {
                name: 'PYTHONUNBUFFERED'
                value: '1'
              }
            ],
            secretEnvVars
          )
        }
      ]
      scale: {
        minReplicas: minReplicas
        maxReplicas: maxReplicas
      }
    }
  }
}

output id string = containerApp.id
output name string = containerApp.name
