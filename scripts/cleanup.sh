#!/usr/bin/env bash
set -euo pipefail
: "${RESOURCE_GROUP:?Set RESOURCE_GROUP (deletes every resource in it)}"
echo "This permanently deletes resource group $RESOURCE_GROUP and all of its resources."
read -r -p "Type DELETE to continue: " confirm
[[ "$confirm" == DELETE ]] || exit 1
az group delete --name "$RESOURCE_GROUP" --yes --no-wait
