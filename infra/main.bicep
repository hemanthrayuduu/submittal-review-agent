// The review app on Azure Container Apps, with Postgres for data and a file share for the PDFs.
// Nothing here has been deployed. docs/DEPLOY.md has the commands and what it costs.

@description('Short name that all resources start with')
@minLength(3)
@maxLength(12)
param name string = 'submittals'
param location string = resourceGroup().location

@description('The app has no login. Only this address range may open it, for example 203.0.113.7/32')
param allowedCidr string

@description('Image to run. Leave empty the first time: the registry has to exist before an image can be put in it')
param image string = ''

@secure()
@minLength(16)
param databasePassword string
@secure()
param anthropicApiKey string
@secure()
@description('Optional. Turns on tracing')
param langsmithApiKey string = ''

var suffix = uniqueString(resourceGroup().id)
var plainName = toLower(replace(name, '-', '')) // registries and storage accounts take letters and digits only
var pullRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '7f951dda-4ed3-4680-a7ca-43fe172d538d')

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: '${name}-logs'
  location: location
  properties: { sku: { name: 'PerGB2018' }, retentionInDays: 30 }
}

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: '${plainName}${suffix}'
  location: location
  sku: { name: 'Basic' }
  properties: { adminUserEnabled: false }
}

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${name}-app'
  location: location
}

resource mayPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(registry.id, identity.id, pullRole)
  scope: registry
  properties: { principalId: identity.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: pullRole }
}

resource database 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' = {
  name: '${name}-${suffix}'
  location: location
  sku: { name: 'Standard_B1ms', tier: 'Burstable' }
  properties: {
    version: '16'
    administratorLogin: 'reviewer'
    administratorLoginPassword: databasePassword
    storage: { storageSizeGB: 32 }
    backup: { backupRetentionDays: 7, geoRedundantBackup: 'Disabled' }
    highAvailability: { mode: 'Disabled' }
  }

  resource extensions 'configurations' = {
    name: 'azure.extensions'
    properties: { value: 'VECTOR', source: 'user-override' }
  }

  // The server takes one change at a time, so these follow each other.
  // This range means "from inside Azure". The password and TLS still apply.
  resource fromAzure 'firewallRules' = {
    name: 'azure'
    dependsOn: [extensions]
    properties: { startIpAddress: '0.0.0.0', endIpAddress: '0.0.0.0' }
  }

  resource reviews 'databases' = {
    name: 'reviews'
    dependsOn: [fromAzure]
  }
}

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: take('${plainName}${suffix}', 24)
  location: location
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: { minimumTlsVersion: 'TLS1_2', allowBlobPublicAccess: false, supportsHttpsTrafficOnly: true }

  resource files 'fileServices' = {
    name: 'default'

    resource share 'shares' = {
      name: 'data'
      properties: { shareQuota: 20 }
    }
  }
}

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: '${name}-env'
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: { customerId: logs.properties.customerId, sharedKey: logs.listKeys().primarySharedKey }
    }
  }

  resource data 'storages' = {
    name: 'data'
    properties: {
      azureFile: {
        accountName: storage.name
        accountKey: storage.listKeys().keys[0].value
        shareName: 'data'
        accessMode: 'ReadWrite'
      }
    }
  }
}

resource app 'Microsoft.App/containerApps@2024-03-01' = if (!empty(image)) {
  name: '${name}-app'
  location: location
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${identity.id}': {} } }
  dependsOn: [mayPull, environment::data, database::reviews, database::extensions, database::fromAzure]
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      ingress: {
        external: true
        targetPort: 8000
        allowInsecure: false
        ipSecurityRestrictions: [{ name: 'only-this-range', action: 'Allow', ipAddressRange: allowedCidr }]
      }
      registries: [{ server: registry.properties.loginServer, identity: identity.id }]
      secrets: concat(
        [
          {
            name: 'database-url'
            value: 'postgresql://reviewer:${uriComponent(databasePassword)}@${database.properties.fullyQualifiedDomainName}:5432/reviews?sslmode=require'
          }
          { name: 'anthropic-key', value: anthropicApiKey }
        ],
        empty(langsmithApiKey) ? [] : [{ name: 'langsmith-key', value: langsmithApiKey }]
      )
    }
    template: {
      // One copy at most: a running review lives in the memory of the process that started it. With nobody looking it
      // goes to zero, and a review cut off that way shows as stopped and can be resumed.
      scale: { minReplicas: 0, maxReplicas: 1 }
      volumes: [
        { name: 'data', storageType: 'AzureFile', storageName: 'data', mountOptions: 'uid=10001,gid=10001,dir_mode=0700,file_mode=0600' }
      ]
      containers: [
        {
          name: 'app'
          image: image
          resources: { cpu: json('1.0'), memory: '2Gi' }
          volumeMounts: [{ volumeName: 'data', mountPath: '/data' }]
          env: concat(
            [
              { name: 'SUBMITTAL_DATABASE_URL', secretRef: 'database-url' }
              { name: 'ANTHROPIC_API_KEY', secretRef: 'anthropic-key' }
            ],
            empty(langsmithApiKey)
              ? []
              : [{ name: 'LANGSMITH_API_KEY', secretRef: 'langsmith-key' }, { name: 'LANGSMITH_TRACING', value: 'true' }]
          )
          probes: [
            { type: 'Liveness', httpGet: { path: '/api/health', port: 8000 }, periodSeconds: 30 }
            { type: 'Startup', httpGet: { path: '/api/health', port: 8000 }, periodSeconds: 5, failureThreshold: 30 }
          ]
        }
      ]
    }
  }
}

output registry string = registry.properties.loginServer
output url string = empty(image) ? '' : 'https://${app!.properties.configuration.ingress.fqdn}'
