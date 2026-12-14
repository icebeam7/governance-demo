#!/usr/bin/env bash
set -euo pipefail
: "${RESOURCE_GROUP:?}"; : "${APIM_NAME:?}"

team="${1:-sales}"
case "$team" in sales|finance|hr) ;; *) echo 'team must be sales, finance, or hr'; exit 2 ;; esac

SUBSCRIPTION_ID=$(az account show --query id -o tsv)
url="https://management.azure.com/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$RESOURCE_GROUP/providers/Microsoft.ApiManagement/service/$APIM_NAME/subscriptions/$team/listSecrets?api-version=2024-05-01"

# Sensitive: only run on a trusted terminal. Never commit or screen-share output.
az rest --method post --url "$url" --query primaryKey -o tsv
