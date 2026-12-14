import xml.etree.ElementTree as ET
from scripts.configure_gateway import policy_xml


def test_agent_policy_fail_closed():
    root=ET.fromstring(policy_xml('governed-agent','governed-support-agent',True))
    assert root.find('.//when').attrib['condition']=='@(true)'
    assert root.find('.//rate-limit-by-key') is not None
    assert root.find('.//authentication-managed-identity') is not None


def test_agent_policy_approved():
    assert '@(false)' in policy_xml('governed-agent','safe-agent',False)


def test_model_policy_has_token_limit():
    root=ET.fromstring(policy_xml('governed-model','safe-agent',True))
    assert root.find('.//llm-token-limit').attrib['tokens-per-minute']=='2000'
