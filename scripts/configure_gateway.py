"""Install APIM policy XML through Azure ARM; default DENY on the agent route.

Requires `az login` and `az rest`; never prints subscription keys.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_VERSION = '2024-05-01'


def policy_xml(api: str, agent_name: str, blocked: bool) -> str:
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,62}', agent_name):
        raise ValueError('Unsafe agent name')
    filename = 'agent.xml' if api == 'governed-agent' else 'model.xml'
    value = (ROOT / 'policies' / filename).read_text()
    return value.replace('__BLOCKED__', str(blocked).lower()).replace('__AGENT_NAME__', agent_name)


def api_policy_uri(subscription: str, rg: str, apim: str, api: str) -> str:
    return (f'https://management.azure.com/subscriptions/{subscription}/resourceGroups/{rg}'
            f'/providers/Microsoft.ApiManagement/service/{apim}/apis/{api}/policies/policy?api-version={API_VERSION}')


def apply_policy(subscription, rg, apim, api, xml):
    payload = json.dumps({'properties': {'format': 'rawxml', 'value': xml}})
    cmd = ['az', 'rest', '--method', 'put', '--url', api_policy_uri(subscription, rg, apim, api),
           '--headers', 'Content-Type=application/json', '--body', payload, '--only-show-errors']
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--subscription', required=True)
    parser.add_argument('--resource-group', required=True)
    parser.add_argument('--apim', required=True)
    parser.add_argument('--agent', default='governed-support-agent')
    parser.add_argument('--state', choices=['blocked', 'approved', 'retired'], default='blocked')
    parser.add_argument('--model-only', action='store_true')
    args = parser.parse_args()
    if not args.model_only:
        apply_policy(args.subscription, args.resource_group, args.apim, 'governed-agent',
                     policy_xml('governed-agent', args.agent, args.state != 'approved'))
    apply_policy(args.subscription, args.resource_group, args.apim, 'governed-model',
                 policy_xml('governed-model', args.agent, False))
    print(f'APIM policy applied. Agent gate: {args.state}; model route: token limits enabled.')
    print('Note: changing the gateway gate does not change Foundry active version or attest to approval.')


if __name__ == '__main__':
    main()
