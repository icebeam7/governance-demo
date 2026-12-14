#!/usr/bin/env bash
set -euo pipefail
: "${AZURE_LOCATION:=swedencentral}"
: "${RESOURCE_GROUP:=rg-foundry-apim-demo}"
: "${RESOURCE_NAME_SUFFIX:=$(date +%s)-$RANDOM}"
: "${FOUNDRY_RESOURCE_NAME:=foundry-governance-$RESOURCE_NAME_SUFFIX}"
: "${FOUNDRY_PROJECT_NAME:=governance-demo}"
: "${APIM_NAME:=apim-governance-$RESOURCE_NAME_SUFFIX}"
: "${PUBLISHER_EMAIL:?Set PUBLISHER_EMAIL}"
: "${FOUNDRY_AGENT_NAME:=governed-support-agent}"
: "${FOUNDRY_MODEL_DEPLOYMENT_NAME:=text-embedding-3-small}"
: "${FOUNDRY_MODEL_VERSION:=1}"
: "${FOUNDRY_GPT_MODEL:=gpt-5.4}"
: "${FOUNDRY_GPT_MODEL_VERSION:=2026-03-05}"

SUBSCRIPTION_ID=$(az account show --query id -o tsv)

az group create -n "$RESOURCE_GROUP" -l "$AZURE_LOCATION" --only-show-errors -o none

# Foundry management semantics differ from the classic Azure AI hub: AIServices + project management.
az cognitiveservices account create -g "$RESOURCE_GROUP" -n "$FOUNDRY_RESOURCE_NAME" -l "$AZURE_LOCATION" --kind AIServices --sku S0 --custom-domain "$FOUNDRY_RESOURCE_NAME" --allow-project-management true --only-show-errors -o none
az cognitiveservices account project create -g "$RESOURCE_GROUP" -n "$FOUNDRY_RESOURCE_NAME" -l "$AZURE_LOCATION" --project-name "$FOUNDRY_PROJECT_NAME" --only-show-errors -o none

PROJECT_ENDPOINT="https://${FOUNDRY_RESOURCE_NAME}.services.ai.azure.com/api/projects/${FOUNDRY_PROJECT_NAME}"

az cognitiveservices account deployment create \
  --name "$FOUNDRY_RESOURCE_NAME" \
  --resource-group "$RESOURCE_GROUP" \
  --deployment-name "$FOUNDRY_MODEL" \
  --model-name "$FOUNDRY_MODEL" \
  --model-version "$FOUNDRY_MODEL_VERSION" \
  --model-format OpenAI \
  --sku-capacity 50 \
  --sku-name GlobalStandard

az cognitiveservices account deployment create \
  --name "$FOUNDRY_RESOURCE_NAME" \
  --resource-group "$RESOURCE_GROUP" \
  --deployment-name "$FOUNDRY_GPT_MODEL" \
  --model-name "$FOUNDRY_GPT_MODEL" \
  --model-version "$FOUNDRY_GPT_MODEL_VERSION" \
  --model-format OpenAI \
  --sku-capacity 150 \
  --sku-name GlobalStandard

az deployment group create -g "$RESOURCE_GROUP" -f infra/main.bicep --parameters apimName="$APIM_NAME" publisherEmail="$PUBLISHER_EMAIL" projectEndpoint="$PROJECT_ENDPOINT" agentName="$FOUNDRY_AGENT_NAME" --only-show-errors -o none

APIM_PID=$(az apim show -g "$RESOURCE_GROUP" -n "$APIM_NAME" --query identity.principalId -o tsv)
FOUNDRY_ID=$(az cognitiveservices account show -g "$RESOURCE_GROUP" -n "$FOUNDRY_RESOURCE_NAME" --query id -o tsv)
USER_OBJECT_ID=$(az ad signed-in-user show --query id -o tsv)

az role assignment create --assignee-object-id "$USER_OBJECT_ID" --assignee-principal-type User --role "Cognitive Services OpenAI User" --scope "$FOUNDRY_ID"

# Role assignment can require elevated access and propagation time.
az role assignment create --assignee-object-id "$APIM_PID" --assignee-principal-type ServicePrincipal --role 'Foundry User' --scope "$FOUNDRY_ID" --only-show-errors -o none || {
  echo 'RBAC assignment failed. An Owner/User Access Administrator must grant Foundry User to APIM managed identity:'
  echo "$APIM_PID"
}

python scripts/configure_gateway.py --subscription "$SUBSCRIPTION_ID" --resource-group "$RESOURCE_GROUP" --apim "$APIM_NAME" --agent "$FOUNDRY_AGENT_NAME" --state blocked
printf '\nFOUNDRY_PROJECT_ENDPOINT=%s\nAPIM_BASE_URL=https://%s.azure-api.net\nAZURE_SUBSCRIPTION_ID=%s\n' "$PROJECT_ENDPOINT" "$APIM_NAME" "$SUBSCRIPTION_ID"
printf 'Create a supported model deployment in Foundry, verify RBAC before running the live tutorial.\n'
