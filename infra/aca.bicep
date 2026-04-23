param uniqueId string
param prefix string
param userAssignedIdentityResourceId string
param userAssignedIdentityClientId string
param openAiEndpoint string
@secure()
param openAiApiKey string
param openAiApiVersion string
param openAiModel string
param openAiReasoningModel string
@secure()
param applicationInsightsConnectionString string
param containerRegistry string = '${prefix}acr${uniqueId}'
param location string = resourceGroup().location
param logAnalyticsWorkspaceName string
param toolsAppExists bool
param orchestratorAppExists bool
param webchatAppExists bool
param emptyContainerImage string = 'mcr.microsoft.com/azuredocs/containerapps-helloworld:latest'

resource logAnalyticsWorkspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: logAnalyticsWorkspaceName
}

// see https://azureossd.github.io/2023/01/03/Using-Managed-Identity-and-Bicep-to-pull-images-with-Azure-Container-Apps/
resource containerAppEnv 'Microsoft.App/managedEnvironments@2023-11-02-preview' = {
  name: '${prefix}-containerAppEnv-${uniqueId}'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${userAssignedIdentityResourceId}': {}
    }
  }
  properties: {
    daprAIConnectionString: applicationInsightsConnectionString
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logAnalyticsWorkspace.properties.customerId
        sharedKey: logAnalyticsWorkspace.listKeys().primarySharedKey
      }
    }
  }
}

// When azd passes parameters, it will tell if apps were already created
// In this case, we don't overwrite the existing image
// See https://johnnyreilly.com/using-azd-for-faster-incremental-azure-container-app-deployments-in-azure-devops#the-does-your-service-exist-parameter
module fetchLatestImageTools './fetch-container-image.bicep' = {
  name: 'tools-app-image'
  params: {
    exists: toolsAppExists
    name: '${prefix}-tools-${uniqueId}'
  }
}

resource toolsContainerApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${prefix}-tools-${uniqueId}'
  location: location
  tags: { 'azd-service-name': 'tools' }
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${userAssignedIdentityResourceId}': {}
    }
  }
  properties: {
    managedEnvironmentId: containerAppEnv.id
    configuration: {
      dapr: {
        enabled: true
        appId: 'agents'
        appPort: 80
      }
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 80
        transport: 'auto'
      }
      registries: [
        {
          server: '${containerRegistry}.azurecr.io'
          identity: userAssignedIdentityResourceId
        }
      ]
    }
    template: {
      scale: {
        minReplicas: 1
        maxReplicas: 1
      }
      containers: [
        {
          name: 'tools'
          image: toolsAppExists ? fetchLatestImageTools.outputs.containers[0].image : emptyContainerImage
          resources: {
            cpu: 1
            memory: '2Gi'
          }
          env: [
            // https://learn.microsoft.com/en-us/answers/questions/1225865/unable-to-get-a-user-assigned-managed-identity-wor
            { name: 'AZURE_CLIENT_ID', value: userAssignedIdentityClientId }
            { name: 'APPLICATIONINSIGHTS_CONNECTIONSTRING', value: applicationInsightsConnectionString }
            { name: 'APPLICATIONINSIGHTS_SERVICE_NAME', value: 'agents' }
            { name: 'AZURE_OPENAI_ENDPOINT', value: openAiEndpoint }
            { name: 'AZURE_OPENAI_CHAT_DEPLOYMENT_NAME', value: openAiModel }
            { name: 'AZURE_OPENAI_PLANNING_DEPLOYMENT_NAME', value: openAiReasoningModel }
            { name: 'AZURE_OPENAI_API_KEY', value: openAiApiKey }
            { name: 'AZURE_OPENAI_API_VERSION', value: openAiApiVersion }
            { name: 'SEMANTICKERNEL_EXPERIMENTAL_GENAI_ENABLE_OTEL_DIAGNOSTICS_SENSITIVE', value: 'true' }
          ]
        }
      ]
    }
  }
}

module fetchLatestImageOrchestrator './fetch-container-image.bicep' = {
  name: 'orchestrator-app-image'
  params: {
    exists: orchestratorAppExists
    name: '${prefix}-orchestrator-${uniqueId}'
  }
}

resource orchestratorContainerApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${prefix}-orchestrator-${uniqueId}'
  location: location
  tags: { 'azd-service-name': 'orchestrator' }
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${userAssignedIdentityResourceId}': {}
    }
  }
  properties: {
    managedEnvironmentId: containerAppEnv.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8088
        transport: 'auto'
      }
      registries: [
        {
          server: '${containerRegistry}.azurecr.io'
          identity: userAssignedIdentityResourceId
        }
      ]
    }
    template: {
      scale: {
        minReplicas: 1
        maxReplicas: 1
      }
      containers: [
        {
          name: 'orchestrator'
          image: orchestratorAppExists ? fetchLatestImageOrchestrator.outputs.containers[0].image : emptyContainerImage
          resources: {
            cpu: 1
            memory: '2Gi'
          }
          env: [
            { name: 'AZURE_CLIENT_ID', value: userAssignedIdentityClientId }
            { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: applicationInsightsConnectionString }
            { name: 'AZURE_OPENAI_ENDPOINT', value: openAiEndpoint }
            { name: 'AZURE_OPENAI_CHAT_DEPLOYMENT_NAME', value: openAiModel }
            { name: 'AZURE_OPENAI_API_VERSION', value: openAiApiVersion }
            { name: 'AZURE_AI_PROJECT_ENDPOINT', value: '${openAiEndpoint}/api/projects/Default' }
            { name: 'DEFAULT_AD_PORT', value: '8088' }
            { name: 'ENABLE_OTEL', value: 'true' }
          ]
        }
      ]
    }
  }
}

module fetchLatestImageWebchat './fetch-container-image.bicep' = {
  name: 'webchat-app-image'
  params: {
    exists: webchatAppExists
    name: '${prefix}-webchat-${uniqueId}'
  }
}

resource webchatContainerApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${prefix}-webchat-${uniqueId}'
  location: location
  tags: { 'azd-service-name': 'webchat' }
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${userAssignedIdentityResourceId}': {}
    }
  }
  properties: {
    managedEnvironmentId: containerAppEnv.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8080
        transport: 'auto'
      }
      registries: [
        {
          server: '${containerRegistry}.azurecr.io'
          identity: userAssignedIdentityResourceId
        }
      ]
    }
    template: {
      scale: {
        minReplicas: 1
        maxReplicas: 1
      }
      containers: [
        {
          name: 'webchat'
          image: webchatAppExists ? fetchLatestImageWebchat.outputs.containers[0].image : emptyContainerImage
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: [
            {
              name: 'ORCHESTRATOR_URL'
              value: 'https://${orchestratorContainerApp.properties.configuration.ingress.fqdn}'
            }
            {
              name: 'TOOLS_URL'
              value: 'https://${toolsContainerApp.properties.configuration.ingress.fqdn}'
            }
          ]
        }
      ]
    }
  }
}

output containerAppEnvironmentId string = containerAppEnv.id
output endpoint string = toolsContainerApp.properties.configuration.ingress.fqdn
output orchestratorEndpoint string = orchestratorContainerApp.properties.configuration.ingress.fqdn
output webchatEndpoint string = webchatContainerApp.properties.configuration.ingress.fqdn
output containerAppEnvDnsSuffix string = containerAppEnv.properties.defaultDomain
