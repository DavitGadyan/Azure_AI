# Deployment

## What you need first

- An Azure subscription with permission to create resources and role assignments.
- Two Entra ID app registrations: the API and the frontend.
- A resource group.

## 1. App registrations

**API.** Expose an API with the scope `access_as_user`, and set the Application ID URI
to `api://ilri-corporate-ai`. Add the delegated Microsoft Graph permissions the tools
need — `User.Read`, `Mail.Read`, `Mail.Send`, `Calendars.ReadWrite`, `Files.Read.All`,
`Sites.Read.All`, `GroupMember.Read.All` — and grant admin consent. A missing consent
surfaces at runtime as `invalid_grant` on the on-behalf-of exchange.

**Frontend.** A single-page application with a redirect URI for the console origin,
and delegated permission to the API's `access_as_user` scope.

## 2. Infrastructure

```bash
az group create -n ilri-ai-rg -l eastus

az deployment group what-if \
  -g ilri-ai-rg \
  --template-file infra/main.bicep \
  --parameters infra/main.parameters.json \
  --parameters apiClientId=<api-app-client-id> \
               containerImage=mcr.microsoft.com/k8se/quickstart:latest

az deployment group create \
  -g ilri-ai-rg \
  --template-file infra/main.bicep \
  --parameters infra/main.parameters.json \
  --parameters apiClientId=<api-app-client-id> \
               containerImage=mcr.microsoft.com/k8se/quickstart:latest
```

Deploy with a placeholder image first: the registry is created by this template, so
the real image cannot exist until after the first deployment. The CD workflow replaces
it on the next run.

Always run `what-if` first. It is the difference between reading a change and
discovering it.

## 3. Federated credentials — no secrets to store

**For the on-behalf-of exchange.** Add a federated identity credential on the API app
registration for the container app's user-assigned managed identity, so the service
can authenticate to Entra ID without a client secret.

**For deployment.** Add a federated credential for GitHub Actions, scoped to this
repository and environment:

- Issuer: `https://token.actions.githubusercontent.com`
- Subject: `repo:<org>/<repo>:environment:production`
- Audience: `api://AzureADTokenExchange`

Then set the repository variables — `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`,
`AZURE_SUBSCRIPTION_ID`, `ACR_NAME`, `RESOURCE_GROUP`, `API_CLIENT_ID`,
`AZURE_OPENAI_ENDPOINT`, `SEARCH_ENDPOINT`, `KEY_VAULT_URI`. These are variables, not
secrets: none of them is a credential.

## 4. The index

```bash
cd backend
APP_ENV=azure SEARCH_ENDPOINT=<...> python -m scripts.create_index
```

Idempotent. The CD workflow runs it after every deployment so the schema and the code
cannot drift.

## 5. Ingestion

The ingestion job reads the SharePoint sites in scope and writes chunks with their
ACLs. Run it after the first deployment and on a schedule appropriate to how often the
corpus changes. `/readyz` reports `"index": "empty"` until it has run.

## 6. Verify

```bash
curl -s https://<app>.azurecontainerapps.io/healthz
curl -s https://<app>.azurecontainerapps.io/readyz
```

Then sign in to the console and ask a question whose answer you can check, as a user
whose permissions you know. Then ask, as a user without access to a restricted
document, for something in it — the correct outcome is that nothing is found.

## Cost expectations

| Resource | Note |
|---|---|
| Container Apps | Scales to zero. Cost follows use. |
| Azure OpenAI | Consumption. Per-run and per-user caps are in configuration. |
| Azure AI Search | The one service with a floor price when idle. |
| PostgreSQL | Burstable tier is adequate for conversation and audit volume. |
| Log Analytics | Retention drives cost. 90 days is the default here. |

## Rollback

See [the runbook](runbook.md). Roll back first, diagnose second.
