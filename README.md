# Govern enterprise AI agents with Microsoft Foundry + Azure API Management

**Companion Git repository for the blog article** [Beyond Deployment: Governing the Enterprise AI Agent Lifecycle with Microsoft Foundry](https://dev.to/icebeam7/beyond-deployment-governing-the-enterprise-ai-agent-lifecycle-with-microsoft-foundry-bp7).

This project creates Foundry prompt-agent versions using Azure AI Projects SDK. 

An APIM gateway proxies the Foundry agent endpoint. Separate APIM subscriptions provide per-team traffic identities. APIM policies enforce request rate, call quotas, a deny-by-default release gate, and an independent token-aware model route. 

A local Streamlit operator panel records illustrative approvals, estimated token-based departmental costs, and retirement actions.

## Architecture

![alt text](image-1.png)

**Security boundaries:** APIM controls calls through its URL; direct Foundry access remains possible for identities already authorized on Foundry. In a real deployment, restrict backend access/networking and RBAC, require Entra-based consumer auth in addition to or instead of subscription keys, centralize telemetry, implement independent approval roles, protect audit storage, and prevent promotion from bypassing the required policy. This repository does not falsely claim full enterprise-grade governance.

## Requirements

- Azure subscription, an available Foundry AI Services region and model, and enough APIM quota.
- `az` CLI, recent Bicep (`az bicep upgrade`), Python 3.10+, `az login`.
- Azure `Owner` or `Contributor` plus `User Access Administrator` (or equivalent) for role assignment; APIM creation permissions. Some organizational policies may prevent Developer tier or managed identities.
- APIM **Developer** tier is billable and can have meaningful provisioning time/cost. The tutorial does **not** use Consumption because its key-based quota/rate policies are not available there.
- Deployment name for a compatible model (e.g. `gpt-5.4`, if actually available in your region/subscription). The model deployment is deliberately a portal action: deployments are capacity- and region-specific.
- Familiarity with the Azure CLI and Microsoft Foundry. API and SDK behavior may evolve.

## Step 1 — Provision Foundry + APIM + team subscriptions

```bash
az login
az account set --subscription '<your-subscription-id>'
az bicep upgrade

export AZURE_LOCATION=swedencentral
export RESOURCE_GROUP=rg-foundry-apim-governance
export FOUNDRY_PROJECT_NAME=governance-demo
export FOUNDRY_AGENT_NAME=governed-support-agent
export PUBLISHER_EMAIL=admin@example.com

bash scripts/provision.sh
export AZURE_SUBSCRIPTION_ID="$(az account show --query id -o tsv)"
```

What the scripts provision:

- Foundry AIServices account and a Foundry project (`az cognitiveservices account ...`).
- APIM Developer with system-assigned managed identity.
- Two APIs, `/agent/responses` and `/model/responses`, plus subscriptions `sales`, `finance`, `hr`.
- The Foundry User role for APIM's principal at the Foundry resource scope (if your identity can assign roles).
- **APIM runtime policies** using ARM `az rest`; the agent route starts **blocked** (403) and both APIs require APIM subscription keys.

## Step 2 — Configure Python

```bash
python -m venv .venv
source .venv/bin/activate          # PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`: `FOUNDRY_PROJECT_ENDPOINT`, `APIM_BASE_URL`, and other variables if needed. No APIM keys are needed in `.env` for this demo. This demo uses a key in Streamlit's masked field or a CLI argument only.

```bash
az login
PYTHONPATH=src python -m streamlit run app_entry.py
```

The Streamlit app is a **local-only demo operator UI**: it does not have Entra authentication/authorization. Do not deploy it publicly or treat the operator's typed approver name as proof of identity.

## Step 3 — Agent version and approval

1. Tab **Versions**: create `v1` with a simple support prompt. It is created in Foundry using `AIProjectClient.agents.create_version` and registered as `pending` in local SQLite.

2. Use **Governance**: record the v1 approval, after reviewing the actual instruction diff, security and evaluation evidence. This demo does **not** automatically evaluate the agent.

3. In the Foundry portal inspect the deployed **agent endpoint** and verify its active version is v1. The endpoint accepts requests to the currently routed agent version: this demo **cannot pin a version** by selecting it in Streamlit.

4. From an authenticated Azure CLI terminal, activate the APIM route only after verifying the released version:

```bash
python scripts/configure_gateway.py --subscription "$AZURE_SUBSCRIPTION_ID" \
 --resource-group "$RESOURCE_GROUP" --apim "$APIM_NAME" \
 --agent "$FOUNDRY_AGENT_NAME" --state approved
```

**Important:** this script changes only the APIM release flag. It is not directly coupled to the SQLite reviewer approval. In production integrate Foundry version targeting, evaluations and promotion with a gated CI/CD approval process; require independent authorization to modify APIM policy.

## Step 4 — Get per-team APIM subscription keys

```bash
export APIM_BASE_URL="https://${APIM_NAME}.azure-api.net"
# Sensitive stdout: use a private terminal; don't log or commit this value.
bash scripts/team_key.sh sales
bash scripts/team_key.sh finance
bash scripts/team_key.sh hr
```

The `sales` key belongs to a distinct APIM subscription from `finance` and `hr`. Rate and quota counters use **APIM's verified subscription ID**, never a caller-provided `X-Team` header. The `x-demo-team` forwarded header is informational only and is overwritten by APIM.

## Step 5 — Invoke and demonstrate APIM enforcement

In **Invoke via APIM**, select the department, paste that department's APIM subscription key, select the locally approved version **after verifying the actual Foundry active route**, and send a prompt. The request travels through the APIM HTTPS hostname—not directly through the Python Foundry client.

Run a reproducible test in a terminal (remove the key from shell history if appropriate):

```bash
read -rs -p 'Sales subscription key: ' SALES_KEY; echo
PYTHONPATH=src python scripts/smoke_gateway.py --key "$SALES_KEY" --repeat 5
unset SALES_KEY
```

Expected once authorized and the policy is propagated: the first 3 requests in a 60-second window may succeed, and additional calls should return **HTTP 429**, subject to any already-consumed quota, model capacity, and network/RBAC failures. The `quota-by-key` adds a 30 calls per 3600 seconds quota. Repeat with a different department's key: it has a separate APIM subscription counter.

Before approval (or after retirement), the agent route should respond with **HTTP 403** from the release gate, without calling Foundry.

### Why both APIM and Foundry?

- The **Foundry model's own TPM quota** protects provider capacity, and is shared according to resource/model quota rules.
- **APIM request rate** protects the agent API per verified department subscription.
- **APIM call quota** caps hourly API requests per subscription (not tokens or dollars).
- **APIM's model token-aware limit** is applied to a separate OpenAI Responses model API, below.

## Step 6 — Demonstrate token governance on a model endpoint

The second APIM API, `POST /model/responses`, forwards to the Foundry project OpenAI-compatible **model** Responses API. APIM's `llm-token-limit` applies because the route uses a supported OpenAI Responses format. It is intentionally **not assumed to meter arbitrary agent response schemas**.

```bash
read -rs -p 'Sales subscription key: ' SALES_KEY; echo
PYTHONPATH=src python scripts/model_limit_demo.py --key "$SALES_KEY" \
  --model "$FOUNDRY_MODEL_DEPLOYMENT_NAME" --repeat 4
unset SALES_KEY
```

Policy example: **2,000 tokens/minute** and **20,000 tokens/day**, per APIM subscription. When a minute limit is exceeded, APIM responds 429; a daily token quota breach produces 403. These are sample limits, not costs or provider throughput guarantees. Token enforcement based on the response may lag one request; concurrency can overshoot. For a vivid controlled demonstration temporarily lower token thresholds in `policies/model.xml` and reapply the policies; avoid falsely asserting a token cap was reached if your output does not actually show it.

## Step 7 — Showback and chargeback

The UI reads `usage.input_tokens` and `usage.output_tokens` from successful **agent** responses through APIM, and records sample cost estimates by selected department. The sample formula is:

`estimated_usd = (input_tokens * input_price_per_1m + output_tokens * output_price_per_1m) / 1_000_000`

The **department** and **version** in this local ledger are demonstration metadata based on the operator selection; the actual billing system is not inferred from them. Other applications calling APIM do not write to this ledger. For enterprise chargeback, correlate trusted APIM subscriptions/Entra identities and model usage in Azure Monitor with Azure Cost Management invoice data; account for tool calls, cached tokens, other services and regional prices. Do not mistake example rates for public price quotations.

## Step 8 — Deprecate and retire

1. Create v2 in Foundry, review/evaluate, approve, and verify Foundry active routing after promotion.
2. Notify callers and migrate their API contract, including conversation or state dependencies.
3. Retire the obsolete version locally in tab **Chargeback and retirement**.
4. Gate the **entire APIM agent API** (it is not a version-specific gate):

```bash
python scripts/configure_gateway.py --subscription "$AZURE_SUBSCRIPTION_ID" \
 --resource-group "$RESOURCE_GROUP" --apim "$APIM_NAME" \
 --agent "$FOUNDRY_AGENT_NAME" --state retired
```

5. Verify the gateway returns 403. Then perform managed endpoint changes, consumer revocation and cleanup through Foundry and Azure as dictated by your dependency inventory and retention policies.

A production system should offer **version-specific routing and measured migration**. Here a single stable agent route exists; blocking it blocks all versions. Do **not** delete a shared Foundry agent or resource without checking dependencies.

## Tests, safety, and troubleshooting

```bash
PYTHONPATH=src:. python -m pytest -q
python -m compileall -q src scripts app_entry.py
```

- `401/403` from Foundry behind APIM: check APIM system-assigned managed identity, *Foundry User* RBAC, propagation, endpoint authorization mode, and token audience `https://ai.azure.com`.
- `401` from APIM: missing/incorrect subscription key, inactive team subscription, or wrong gateway hostname.
- `403` from APIM: approval gate still blocked, or model token quota exceeded; inspect response message/policy trace and which API you called.
- `404` from Foundry: verify the project endpoint, agent name and available route; make sure an agent exists and has an active version.
- `429`: could originate from APIM's request limit, APIM's model token limit, or the underlying model deployment. Inspect headers and traces to identify the source.
- Invalid policy (`One or more fields contain incorrect values`): verify your APIM tier supports the policy and that Foundry's API/route still matches current service documentation. Use APIM policy editor validation.
- `az cognitiveservices account project create` unsupported: update Azure CLI, inspect the Foundry resource quickstart, or create the project in the portal.
- Long initial APIM provisioning is normal; it is a paid persistent service until removed.

**Known gaps:** 

- No automatic evaluation score gate
- No proof-of-approver identity
- No live Foundry version reconciliation
- No budget-based hard stop
- No central tamper-resistant audit
- No private endpoint
- No production deployment of the Streamlit control plane. 

These are deliberate and listed to not confuse an educational example with a security compliance guarantee.

## Cleanup (important: APIM incurs charges)

```bash
bash scripts/cleanup.sh
```

This deletes the **entire** configured resource group after typing DELETE. Keep unrelated production resources out of the demo resource group.

## References

- [Govern enterprise agent lifecycle — Microsoft Learn](https://learn.microsoft.com/en-us/training/modules/aaai-govern-enterprise-agent-lifecycle-azure/)
- [Foundry prompt agent quickstart](https://learn.microsoft.com/en-us/azure/foundry/agents/quickstarts/prompt-agent?tabs=python)
- [Foundry SDK 2.x quickstart](https://learn.microsoft.com/en-us/azure/foundry/quickstarts/get-started-code?pivots=rest-api)
- [Azure APIM AI gateway](https://learn.microsoft.com/en-us/azure/api-management/genai-gateway-capabilities)
- [APIM rate-limit-by-key](https://learn.microsoft.com/en-us/azure/api-management/rate-limit-by-key-policy)
- [APIM quota-by-key](https://learn.microsoft.com/en-us/azure/api-management/quota-by-key-policy)
- [APIM llm-token-limit](https://learn.microsoft.com/en-us/azure/api-management/llm-token-limit-policy)
- [Foundry Entra authentication](https://learn.microsoft.com/en-us/azure/foundry/concepts/authentication-authorization-foundry)
- [APIM Foundry API import](https://learn.microsoft.com/en-us/azure/api-management/azure-ai-foundry-api)
- [Foundry AI Gateway integration and migration guidance](https://learn.microsoft.com/en-us/azure/foundry/configuration/enable-ai-api-management-gateway-portal)
