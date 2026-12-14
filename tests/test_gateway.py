from unittest.mock import patch, Mock
import pytest
from governance_demo.gateway import invoke_agent, GatewayError


def test_gateway_uses_apim_key_and_returns_usage():
    fake=Mock(ok=True,status_code=200)
    fake.json.return_value={'output':[{'content':[{'type':'output_text','text':'Hi'}]}], 'usage':{'input_tokens':7,'output_tokens':2}}
    with patch('governance_demo.gateway.requests.post', return_value=fake) as post:
        answer, inp, out, status=invoke_agent('hello','valid-key','https://gateway.test')
        assert (answer,inp,out,status)==('Hi',7,2,200)
        assert post.call_args.kwargs['headers']['Ocp-Apim-Subscription-Key']=='valid-key'
        assert post.call_args.args[0]=='https://gateway.test/agent/responses'


def test_apim_throttle_is_not_swallowed():
    fake=Mock(ok=False,status_code=429,text='rate exceeded')
    with patch('governance_demo.gateway.requests.post', return_value=fake):
        with pytest.raises(GatewayError) as err: invoke_agent('hello','key','https://gateway.test')
    assert err.value.status==429
