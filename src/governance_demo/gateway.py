"""APIM is the ONLY invocation path in this tutorial (subscription-key auth)."""
import os
import requests


class GatewayError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(f'APIM returned HTTP {status}: {detail[:450]}')
        self.status = status


def invoke_agent(question: str, subscription_key: str, base_url: str | None = None):
    if not subscription_key:
        raise ValueError('APIM subscription key required')
    endpoint = (base_url or os.environ['APIM_BASE_URL']).rstrip('/') + '/agent/responses'
    response = requests.post(endpoint, headers={
        'Ocp-Apim-Subscription-Key': subscription_key,
        'Content-Type': 'application/json',
    }, json={'input': question, 'stream': False}, timeout=120)
    if not response.ok:
        raise GatewayError(response.status_code, response.text)
    payload = response.json()
    usage = payload.get('usage') or {}
    answer = ''.join(c.get('text','') for entry in payload.get('output', [])
                     for c in entry.get('content', []) if c.get('type') == 'output_text')
    return answer, usage.get('input_tokens'), usage.get('output_tokens'), response.status_code


def invoke_model(question: str, subscription_key: str, deployment: str, base_url: str | None = None):
    endpoint = (base_url or os.environ['APIM_BASE_URL']).rstrip('/') + '/model/responses'
    response = requests.post(endpoint, headers={'Ocp-Apim-Subscription-Key': subscription_key},
                             json={'model': deployment, 'input': question, 'max_output_tokens': 100}, timeout=120)
    if not response.ok:
        raise GatewayError(response.status_code, response.text)
    return response.json(), response.headers.get('x-demo-tokens-consumed')
