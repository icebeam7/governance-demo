"""Exercise the APIM token-aware model route using Foundry responses."""
import argparse
from governance_demo.gateway import invoke_model, GatewayError
p=argparse.ArgumentParser()
p.add_argument('--key',required=True)
p.add_argument('--model',required=True)
p.add_argument('--repeat',type=int,default=4)
a=p.parse_args()
for i in range(a.repeat):
    try:
        result,consumed=invoke_model('Explain why governance matters in 30 words.',a.key,a.model)
        print(f'{i+1}: success, usage={result.get("usage")}, apim_tokens={consumed}')
    except GatewayError as exc:
        print(f'{i+1}: HTTP {exc.status}: {exc}')
