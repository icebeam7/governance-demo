"""Produces actual gateway HTTP statuses, no mock calls."""
import argparse
import os
from governance_demo.gateway import invoke_agent, GatewayError

p=argparse.ArgumentParser()
p.add_argument('--key', required=True)
p.add_argument('--repeat',type=int,default=5)
p.add_argument('--question',default='Explain API governance in one sentence.')
a=p.parse_args()
for i in range(a.repeat):
    try:
        text,inp,out,status=invoke_agent(a.question,a.key)
        print(f'{i+1}: HTTP {status}, tokens={inp}/{out}, answer={text[:100]}')
    except GatewayError as exc:
        print(f'{i+1}: HTTP {exc.status} - {exc}')
