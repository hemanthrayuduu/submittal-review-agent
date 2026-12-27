# Deploying to Azure

**Status: written and compiled, never deployed.** It creates resources that cost money, in a subscription only you can
choose.

What it makes: one container (Azure Container Apps), a small Postgres with pgvector, a file share for the PDFs, a
private image registry and a log workspace. See [infra/main.bicep](../infra/main.bicep).

## Before you start

- **There is no login in this app.** The template only lets in the address range you give. To open it to more people, put
  [Container Apps authentication](https://learn.microsoft.com/azure/container-apps/authentication) in front first.
- You need an Anthropic API key. The `--local` option that uses a signed-in Claude Code is for your own computer only.
- Expect about $20 a month while idle, at list prices for East US in December 2026: Postgres B1ms $12.41 plus its
  storage, registry $5.00. The container goes to zero when nobody is looking. Model calls come on top.

## Commands

```bash
az login
az account set --subscription "<yours>"
az group create --name submittal-review --location eastus

# 1. Everything except the app. The registry has to exist before an image can go in it.
read -rs DB_PASSWORD && read -rs ANTHROPIC_API_KEY
MY_IP="$(curl -4 -s https://api.ipify.org)/32"
az deployment group create --resource-group submittal-review --template-file infra/main.bicep \
  --parameters allowedCidr="$MY_IP" databasePassword="$DB_PASSWORD" anthropicApiKey="$ANTHROPIC_API_KEY"

# 2. Build the image in Azure. No Docker needed on your computer.
REGISTRY="$(az deployment group show -g submittal-review -n main --query properties.outputs.registry.value -o tsv)"
TAG="$(git rev-parse --short HEAD)"
az acr build --registry "${REGISTRY%%.*}" --image "submittal-review:$TAG" .

# 3. The app
az deployment group create --resource-group submittal-review --template-file infra/main.bicep \
  --parameters allowedCidr="$MY_IP" databasePassword="$DB_PASSWORD" anthropicApiKey="$ANTHROPIC_API_KEY" \
               image="$REGISTRY/submittal-review:$TAG" \
  --query properties.outputs.url.value -o tsv
```

Remove everything again with `az group delete --name submittal-review`. This deletes the reviews too.

## Good to know

- One copy runs at most. A review lives in the process that started it, so a second copy would not know about it.
- When the app goes to zero in the middle of a review, that review shows as stopped. Resume continues it without
  repeating finished work.
- Passing keys on the command line leaves them in the deployment's secure parameters only, not in its history.
