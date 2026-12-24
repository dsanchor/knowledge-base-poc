targetScope = 'resourceGroup'

param principalId string
param location string = resourceGroup().location
param searchName string
param foundryName string

var suffix = uniqueString(subscription().id, resourceGroup().id)
var blobContributor = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'ba92f5b4-2d11-453d-a403-e96b0029c9fe')
var tableContributor = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '0a9a7e1f-b9d0-4cc4-a60d-0319b160aaa3')
var openAIUser = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd')

resource search 'Microsoft.Search/searchServices@2025-05-01' existing = {
  name: searchName
}

resource foundry 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = {
  name: foundryName
}

resource graphStorage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'stgraph${suffix}'
  location: location
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  properties: {
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    minimumTlsVersion: 'TLS1_2'
    publicNetworkAccess: 'Enabled'
    supportsHttpsTrafficOnly: true
  }
}

resource graphBlobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: graphStorage
  name: 'default'
  properties: {
    isVersioningEnabled: false
    deleteRetentionPolicy: {
      enabled: true
      days: 7
    }
  }
}

resource graphContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: graphBlobService
  name: 'graph-knowledge'
  properties: {
    publicAccess: 'None'
  }
}

resource searchWritesGraphCacheBlobs 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: graphStorage
  name: guid(graphStorage.id, search.id, blobContributor)
  properties: {
    principalId: search.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: blobContributor
  }
}

resource searchWritesGraphCacheTables 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: graphStorage
  name: guid(graphStorage.id, search.id, tableContributor)
  properties: {
    principalId: search.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: tableContributor
  }
}

resource searchUsesFoundryModels 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: foundry
  name: guid(foundry.id, search.id, openAIUser)
  properties: {
    principalId: search.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: openAIUser
  }
}

resource userUploadsGraphBlobs 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: graphContainer
  name: guid(graphContainer.id, principalId, blobContributor)
  properties: {
    principalId: principalId
    principalType: 'User'
    roleDefinitionId: blobContributor
  }
}

output graphStorageId string = graphStorage.id
output graphStorageName string = graphStorage.name
output graphContainerName string = graphContainer.name
