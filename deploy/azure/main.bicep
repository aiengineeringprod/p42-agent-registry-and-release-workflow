// Reference deployment description for the registry API on Azure Container Apps with PostgreSQL Flexible Server.
// Not deployed or validated against Azure in this project. Parameters are placeholders.
@description('Azure region')
param location string = resourceGroup().location
@description('Container image for the API (built from backend/Dockerfile)')
param apiImage string
@description('Set to false in Azure so keys come from configuration, not fixtures')
param fixtureMode bool = false
@description('PostgreSQL administrator login')
param dbAdminLogin string = 'p42admin'
@description('Supplied through Key Vault or a secure parameter file, never committed')
@secure()
param dbAdminPassword string

var namePrefix = 'p42-registry'

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: '${namePrefix}-logs'
  location: location
  properties: { retentionInDays: 30, sku: { name: 'PerGB2018' } }
}

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${namePrefix}-identity'
  location: location
}

resource pg 'Microsoft.DBforPostgreSQL/flexibleServers@2023-06-01-preview' = {
  name: '${namePrefix}-pg'
  location: location
  sku: { name: 'Standard_B1ms', tier: 'Burstable' }
  properties: {
    version: '16'
    administratorLogin: dbAdminLogin
    administratorLoginPassword: dbAdminPassword
    storage: { storageSizeGB: 32 }
    backup: { backupRetentionDays: 7, geoRedundantBackup: 'Disabled' }
  }
}

resource env 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: '${namePrefix}-env'
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: { customerId: logs.properties.customerId, sharedKey: logs.listKeys().primarySharedKey }
    }
  }
}

resource api 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${namePrefix}-api'
  location: location
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${identity.id}': {} } }
  properties: {
    managedEnvironmentId: env.id
    configuration: {
      ingress: { external: false, targetPort: 8000, transport: 'http' }
      secrets: [ { name: 'db-password', value: dbAdminPassword } ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: apiImage
          env: [
            { name: 'FIXTURE_MODE', value: string(fixtureMode) }
            { name: 'DATABASE_URL', value: 'postgresql+asyncpg://${dbAdminLogin}@${pg.properties.fullyQualifiedDomainName}:5432/p42' }
            { name: 'DB_PASSWORD', secretRef: 'db-password' }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 3 }
    }
  }
}

output apiFqdn string = api.properties.latestRevisionFqdn
