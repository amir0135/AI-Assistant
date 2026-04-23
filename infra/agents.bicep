param uniqueId string
param prefix string
param userAssignedIdentityResourceId string
param userAssignedIdentityPrincipalId string
param acrEndpoint string
param acrResourceId string
param appInsightsConnectionString string
param appInsightsResourceId string

// Region-based model availability
var gpt54Regions = ['swedencentral']
var supportsGpt54 = contains(gpt54Regions, resourceGroup().location)

resource account 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: '${prefix}-aif-${uniqueId}'
  location: resourceGroup().location
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  identity: {
    type: 'SystemAssigned, UserAssigned'
    userAssignedIdentities: {
      '${userAssignedIdentityResourceId}': {}
    }
  }
  properties: {
    apiProperties: {}
    customSubDomainName: '${prefix}-aif-${uniqueId}'
    publicNetworkAccess: 'Enabled'
    networkAcls: {
      defaultAction: 'Allow'
      ipRules: []
      virtualNetworkRules: []
    }
    allowProjectManagement: true
  }
}

resource aiProject 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' = {
  name: 'Default'
  parent: account
  location: resourceGroup().location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {}
}

resource defender 'Microsoft.CognitiveServices/accounts/defenderForAISettings@2025-06-01' = {
  name: 'Default'
  parent: account
  properties: {
    state: 'Disabled'
  }
}

// ACR connection — required for hosted agent containers to pull images
resource acrConnection 'Microsoft.CognitiveServices/accounts/connections@2025-06-01' = {
  name: 'acr'
  parent: account
  properties: {
    authType: 'ManagedIdentity'
    category: 'ContainerRegistry'
    target: acrEndpoint
    isSharedToAll: true
    credentials: {
      clientId: userAssignedIdentityPrincipalId
      resourceId: acrResourceId
    }
    metadata: {
      ApiType: 'Azure'
      ResourceId: acrResourceId
    }
  }
}

// Application Insights connection
resource appinConnection 'Microsoft.CognitiveServices/accounts/connections@2025-06-01' = {
  name: 'appin'
  parent: account
  properties: {
    authType: 'ApiKey'
    category: 'AppInsights'
    target: appInsightsResourceId
    isSharedToAll: true
    credentials: {
      key: appInsightsConnectionString
    }
    metadata: {
      ApiType: 'Azure'
      ResourceId: appInsightsResourceId
    }
  }
}

resource deployment 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = {
  name: 'gpt-4.1'
  parent: account
  dependsOn: [defender]
  sku: {
    name: 'GlobalStandard'
    capacity: 120
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-4.1'
      version: '2025-04-14'
    }
    versionUpgradeOption: 'OnceNewDefaultVersionAvailable'
    currentCapacity: 120
    raiPolicyName: 'Microsoft.DefaultV2'
  }
}

resource deploymentGpt54 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = if (supportsGpt54) {
  name: 'gpt-5.4'
  parent: account
  dependsOn: [deployment]
  sku: {
    name: 'GlobalStandard'
    capacity: 120
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-5.4'
    }
    versionUpgradeOption: 'OnceNewDefaultVersionAvailable'
    currentCapacity: 120
    raiPolicyName: 'Microsoft.DefaultV2'
  }
}

resource deployment2 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = {
  name: 'o4-mini'
  parent: account
  dependsOn: supportsGpt54 ? [deploymentGpt54] : [deployment]
  sku: {
    name: 'GlobalStandard'
    capacity: 120
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'o4-mini'
      version: '2025-04-16'
    }
    versionUpgradeOption: 'OnceNewDefaultVersionAvailable'
    currentCapacity: 120
    raiPolicyName: 'Microsoft.DefaultV2'
  }
}

resource accountOwnerRoleAssignment 'Microsoft.Authorization/roleAssignments@2020-04-01-preview' = {
  name: guid(account.id, userAssignedIdentityPrincipalId, 'Azure AI Account Owner')
  scope: account
  properties: {
    roleDefinitionId: resourceId('Microsoft.Authorization/roleDefinitions', 'e47c6f54-e4a2-4754-9501-8e0985b135e1')
    principalId: userAssignedIdentityPrincipalId
    principalType: 'ServicePrincipal'
  }
}

resource projectManagerRoleAssignment 'Microsoft.Authorization/roleAssignments@2020-04-01-preview' = {
  name: guid(account.id, userAssignedIdentityPrincipalId, 'Azure AI Project Manager')
  scope: account
  properties: {
    roleDefinitionId: resourceId('Microsoft.Authorization/roleDefinitions', 'eadc314b-1a2d-4efa-be10-5d325db5065e')
    principalId: userAssignedIdentityPrincipalId
    principalType: 'ServicePrincipal'
  }
}

// resource projectCapabilityHost 'Microsoft.CognitiveServices/accounts/projects/capabilityHosts@2025-06-01' = {
//   name: projectCapHost
//   parent: aiProject
//   properties: {
//     capabilityHostKind: 'Agents'
//     threadStorageConnections: threadConnections
//   }
//   dependsOn: [
//     accountCapabilityHost
//   ]
// }

output accountName string = account.name
output accountPrincipalId string = account.identity.principalId
output openAIEndpoint string = account.properties.endpoint
output chatDeploymentName string = supportsGpt54 ? 'gpt-5.4' : deployment.name
output reasoningDeploymentName string = deployment2.name
output openAIApiVersion string = supportsGpt54 ? '2025-04-01-preview' : '2025-03-01-preview'
output aiProjectEndpoint string = '${account.properties.endpoint}api/projects/${aiProject.name}'
