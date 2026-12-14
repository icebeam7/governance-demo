@description('Globally unique APIM service name, lowercase letters and digits only.')
param apimName string
@description('APIM publisher email (reachable mailbox).')
param publisherEmail string
param publisherName string = 'Foundry Governance Demo'
@description('Your existing Foundry project endpoint; keep trailing slash off.')
param projectEndpoint string
@description('Agent endpoint name, created by Foundry agent SDK.')
param agentName string = 'governed-support-agent'
param location string = resourceGroup().location

resource apim 'Microsoft.ApiManagement/service@2024-05-01' = {
  name: apimName
  location: location
  sku: { name: 'Developer', capacity: 1 }
  identity: { type: 'SystemAssigned' }
  properties: { publisherEmail: publisherEmail, publisherName: publisherName }
}

// Model and agent routes intentionally differ: the model route supports token-aware policies.
resource agentApi 'Microsoft.ApiManagement/service/apis@2024-05-01' = {
  parent: apim
  name: 'governed-agent'
  properties: {
    displayName: 'Governed Foundry Agent'
    path: 'agent'
    protocols: ['https']
    subscriptionRequired: true
    serviceUrl: projectEndpoint
    type: 'http'
  }
}
resource agentOp 'Microsoft.ApiManagement/service/apis/operations@2024-05-01' = {
  parent: agentApi
  name: 'post-agent-response'
  properties: {
    displayName: 'Invoke Foundry agent'
    method: 'POST'
    urlTemplate: '/responses'
    request: { representations: [{ contentType: 'application/json' }] }
    responses: [{ statusCode: 200 }]
  }
}
resource modelApi 'Microsoft.ApiManagement/service/apis@2024-05-01' = {
  parent: apim
  name: 'governed-model'
  properties: {
    displayName: 'Governed Foundry Model'
    path: 'model'
    protocols: ['https']
    subscriptionRequired: true
    serviceUrl: projectEndpoint
    type: 'http'
  }
}
resource modelOp 'Microsoft.ApiManagement/service/apis/operations@2024-05-01' = {
  parent: modelApi
  name: 'post-model-response'
  properties: {
    displayName: 'Invoke Foundry model via Responses API'
    method: 'POST'
    urlTemplate: '/responses'
    request: { representations: [{ contentType: 'application/json' }] }
    responses: [{ statusCode: 200 }]
  }
}
// Deliberately separate subscriptions: each team has an APIM-authenticated identity.
resource sales 'Microsoft.ApiManagement/service/subscriptions@2024-05-01' = {
  parent: apim
  name: 'sales'
  properties: { displayName: 'Sales demo team', scope: '/apis', state: 'active' }
}
resource finance 'Microsoft.ApiManagement/service/subscriptions@2024-05-01' = {
  parent: apim
  name: 'finance'
  properties: { displayName: 'Finance demo team', scope: '/apis', state: 'active' }
}
resource hr 'Microsoft.ApiManagement/service/subscriptions@2024-05-01' = {
  parent: apim
  name: 'hr'
  properties: { displayName: 'HR demo team', scope: '/apis', state: 'active' }
}
output gatewayBaseUrl string = 'https://${apimName}.azure-api.net'
output apimPrincipalId string = apim.identity.principalId
output foundryAgentName string = agentName
