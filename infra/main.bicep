targetScope = 'subscription'

@minLength(1)
@maxLength(64)
@description('Name of the environment that can be used as part of naming resource convention')
param environmentName string

@description('The current user ID, to assign RBAC permissions to')
param currentUserId string

@description('Prefix for all resources, used in naming convention')
param prefix string = 'tl'

@description('Optional unique identifier for resource naming. If not provided, a unique one will be generated.')
param uniqueId string = ''

@minLength(1)
@description('Primary location for all resources')
param location string

// AZD managed parameters
param toolsAppExists bool = false
param orchestratorAppExists bool = false
param webchatAppExists bool = false
param runningOnGh string = ''

@description('Deploy Azure AI Search for knowledge base support')
param deploySearch bool = false

var tags = {
  'azd-env-name': environmentName
  SecurityControl: 'Ignore'
}

resource rg 'Microsoft.Resources/resourceGroups@2022-09-01' = {
  name: 'rg-${environmentName}'
  location: location
  tags: tags
}

var computedUniqueId = uniqueString(rg.id, rg.location)
var effectiveUniqueId = empty(uniqueId) ? computedUniqueId : uniqueId
var principalType = empty(runningOnGh) ? 'User' : 'ServicePrincipal'

module uami './uami.bicep' = {
  name: 'uami'
  scope: rg
  params: {
    uniqueId: effectiveUniqueId
    prefix: prefix
    location: location
  }
}

module appin './appin.bicep' = {
  name: 'appin'
  scope: rg
  params: {
    uniqueId: effectiveUniqueId
    prefix: prefix
    location: location
    userAssignedIdentityPrincipalId: uami.outputs.principalId
  }
}

module acrModule './acr.bicep' = {
  name: 'acr'
  scope: rg
  params: {
    uniqueId: effectiveUniqueId
    prefix: prefix
    userAssignedIdentityPrincipalId: uami.outputs.principalId
    location: location
  }
}

module agents 'agents.bicep' = {
  name: 'agents'
  scope: rg
  params: {
    uniqueId: effectiveUniqueId
    prefix: prefix
    userAssignedIdentityResourceId: uami.outputs.identityId
    userAssignedIdentityPrincipalId: uami.outputs.principalId
    acrEndpoint: acrModule.outputs.acrEndpoint
    acrResourceId: acrModule.outputs.acrResourceId
    appInsightsConnectionString: appin.outputs.applicationInsightsConnectionString
    appInsightsResourceId: appin.outputs.applicationInsightsResourceId
  }
}

module storage 'storage.bicep' = if (deploySearch) {
  name: 'storage'
  scope: rg
  params: {
    uniqueId: effectiveUniqueId
    prefix: prefix
    location: location
    userAssignedIdentityPrincipalId: uami.outputs.principalId
    aiServicesPrincipalId: agents.outputs.accountPrincipalId
  }
}

module search 'search.bicep' = if (deploySearch) {
  name: 'search'
  scope: rg
  params: {
    uniqueId: effectiveUniqueId
    prefix: prefix
    location: location
    userAssignedIdentityPrincipalId: uami.outputs.principalId
    storageAccountId: storage.outputs.storageAccountId
    aiServicesPrincipalId: agents.outputs.accountPrincipalId
  }
}

module aca './aca.bicep' = {
  name: 'aca'
  scope: rg
  params: {
    uniqueId: effectiveUniqueId
    prefix: prefix
    userAssignedIdentityResourceId: uami.outputs.identityId
    containerRegistry: acrModule.outputs.acrName
    location: location
    logAnalyticsWorkspaceName: appin.outputs.logAnalyticsWorkspaceName
    applicationInsightsConnectionString: appin.outputs.applicationInsightsConnectionString
    openAiApiKey: '' // Force ManId, otherwise set openAI.listKeys().key1
    openAiEndpoint: agents.outputs.openAIEndpoint
    openAiModel: agents.outputs.chatDeploymentName
    openAiReasoningModel: agents.outputs.reasoningDeploymentName
    openAiApiVersion: agents.outputs.openAIApiVersion
    userAssignedIdentityClientId: uami.outputs.clientId
    toolsAppExists: toolsAppExists
    orchestratorAppExists: orchestratorAppExists
    webchatAppExists: webchatAppExists
  }
}

// These outputs are copied by azd to .azure/<env name>/.env file
// post provision script will use these values, too
output AZURE_RESOURCE_GROUP string = rg.name
output APPLICATIONINSIGHTS_CONNECTIONSTRING string = appin.outputs.applicationInsightsConnectionString
output AZURE_TENANT_ID string = subscription().tenantId
output AZURE_USER_ASSIGNED_IDENTITY_ID string = uami.outputs.identityId
output AZURE_CONTAINER_REGISTRY_ENDPOINT string = acrModule.outputs.acrEndpoint
output AZURE_OPENAI_CHAT_DEPLOYMENT_NAME string = agents.outputs.chatDeploymentName
output AZURE_OPENAI_REASONING_DEPLOYMENT_NAME string = agents.outputs.reasoningDeploymentName
output AZURE_OPENAI_ENDPOINT string = agents.outputs.openAIEndpoint
output AZURE_OPENAI_API_VERSION string = agents.outputs.openAIApiVersion
output RESOURCE_GROUP string = rg.name
output RESOURCE_GROUP_LOCATION string = rg.location
output CONTAINER_APP_ENV_ID string = aca.outputs.containerAppEnvironmentId
output ACR_NAME string = acrModule.outputs.acrName
output USER_ASSIGNED_IDENTITY_RESOURCE_ID string = uami.outputs.identityId
output SUBSCRIPTION_ID string = subscription().subscriptionId
output AZURE_AI_PROJECT_ENDPOINT string = agents.outputs.aiProjectEndpoint
output PREFIX string = prefix
output UNIQUE_ID string = effectiveUniqueId
output TOOLS_URL string = aca.outputs.endpoint
output ORCHESTRATOR_URL string = aca.outputs.orchestratorEndpoint
output CONTAINER_APP_ENV_DNS_SUFFIX string = aca.outputs.containerAppEnvDnsSuffix
output AZURE_SEARCH_ENDPOINT string = deploySearch ? search.outputs.endpoint : ''
output AZURE_STORAGE_ACCOUNT_NAME string = deploySearch ? storage.outputs.storageAccountName : ''
output AI_SERVICES_NAME string = agents.outputs.accountName
