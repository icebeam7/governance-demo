"""Demo-only operator panel; keep it on localhost, never publish without Entra auth."""
import os
import streamlit as st
from dotenv import load_dotenv
from .core import Governance, Policy

load_dotenv()
st.set_page_config(page_title='Governed agents · Foundry + APIM', layout='wide')
db = Governance(os.getenv('GOVERNANCE_DB', './governance.db'))
policy = Policy.from_env()


def render_version_creation_job():
    job = st.session_state.get('version_creation_job')
    if job is None:
        feedback = st.session_state.get('version_creation_feedback')
        if feedback:
            level, message = feedback
            if level == 'success':
                st.success(message)
            else:
                st.error(message)
                st.info('Confirm that `az login` is active, the Foundry project endpoint and model deployment are correct, and your identity has Foundry access.')
        return

    try:
        finished_pid, _ = os.waitpid(job['pid'], os.WNOHANG)
    except ChildProcessError:
        finished_pid = job['pid']
    if finished_pid == 0:
        st.info('Creating the agent version in Foundry...')
        return

    from .foundry import finish_version_creation
    try:
        version = finish_version_creation(job)
        db.register(version)
        feedback = (
            'success',
            f'Foundry version {version} created; LOCAL approval status=pending.',
        )
    except Exception as exc:
        feedback = (
            'error',
            f'Could not create the Foundry agent version: {exc}',
        )
    finally:
        st.session_state.pop('version_creation_job', None)

    st.session_state['version_creation_feedback'] = feedback
    level, message = feedback
    if level == 'success':
        st.success(message)
    else:
        st.error(message)
        st.info('Confirm that `az login` is active, the Foundry project endpoint and model deployment are correct, and your identity has Foundry access.')


st.title('Governed Agent Lifecycle · Microsoft Foundry + APIM')
st.caption('Foundry SDK + actual APIM requests. Local SQLite records approvals/estimates; APIM policies enforce gateway traffic.')
a,b,c,d,e = st.tabs(['1 · Versions', '2 · Governance', '3 · Invoke via APIM', '4 · Model token limits', '5 · Chargeback and retirement'])
with a:
    instructions = st.text_area('Foundry prompt agent instructions', 'You are an enterprise support assistant. Answer clearly. Do not invent policies.', height=120)
    job_running = st.session_state.get('version_creation_job') is not None
    if st.button('Create Foundry agent version', disabled=job_running):
        try:
            from .foundry import required_setting, start_version_creation
            required_setting('FOUNDRY_PROJECT_ENDPOINT')
            required_setting('FOUNDRY_MODEL_DEPLOYMENT_NAME')
            st.session_state['version_creation_job'] = start_version_creation(instructions)
            st.session_state.pop('version_creation_feedback', None)
        except Exception as exc:
            st.error(f'Could not create the Foundry agent version: {exc}')
            st.info('Confirm that `az login` is active, the Foundry project endpoint and model deployment are correct, and your identity has Foundry access.')
    render_version_creation_job()
    if st.session_state.get('version_creation_job') is not None:
        st.button('Refresh creation status')
    st.dataframe(db.versions(), width='stretch')
with b:
    pending=[v['version'] for v in db.versions() if v['status']=='pending']
    ver=st.selectbox('Pending version', pending) if pending else None
    approver=st.text_input('Reviewer identity (demo field)')
    
    if st.button('Record local approval', disabled=not pending):
        try:
            db.approve(ver,approver)
            st.success('Approval recorded in local SQLite. The APIM gateway remains BLOCKED until an authorized operator promotes it.')
        except Exception as exc: st.error(str(exc))
    
    st.markdown('**Controlled release (run separately in an Azure CLI terminal):**')
    st.code('python scripts/configure_gateway.py --subscription "$AZURE_SUBSCRIPTION_ID" --resource-group "$RESOURCE_GROUP" --apim "$APIM_NAME" --agent "$FOUNDRY_AGENT_NAME" --state approved',language='bash')
    st.warning('Before releasing, verify the Foundry ACTIVE ROUTE is the approved version. The script changes the gateway gate but cannot pin or verify a Foundry version.')
with c:
    teams=['sales','finance','hr']
    team=st.selectbox('Department (actual APIM key must correspond to this department)',teams)
    key=st.text_input('APIM team subscription key (not persisted)', type='password', key='agentkey')
    version=st.selectbox('Approved Foundry version for cost attribution', [v['version'] for v in db.versions() if v['status']=='approved']) if any(v['status']=='approved' for v in db.versions()) else None
    question=st.text_area('Agent input','How should a customer report an incorrect invoice?')
    routed=st.checkbox('I verified the active Foundry version matches this approved version')
    if st.button('Invoke agent THROUGH APIM',disabled=not (key and version and routed)):
        try:
            from .gateway import invoke_agent
            answer,inp,out,status=invoke_agent(question,key)
            st.success(f'APIM returned HTTP {status}')
            st.write(answer)
            if inp is None or out is None:
                db.log('missing_token_usage',version=version,team=team,detail='Foundry did not return token usage; no cost recorded')
                st.warning('Token usage missing; cannot calculate reliable estimate.')
            else:
                cost=db.record_usage(version,team,int(inp),int(out),policy)
                st.caption(f'Tokens: {inp} input / {out} output · Estimated allocation ${cost:.6f}')
        except Exception as exc:
            db.log('gateway_request_failed',version=str(version or ''),team=team,detail=str(exc)[:400])
            st.error(str(exc))
    st.info('Send 4 requests in a minute using the same APIM subscription key to demonstrate HTTP 429; alternate department keys have independent counters.')
with d:
    st.markdown('The model API supports the APIM **llm-token-limit** policy. It is not applied to the agent protocol.')
    modelkey=st.text_input('APIM subscription key',type='password',key='modelkey')
    model=st.text_input('Actual Foundry model deployment name',value=os.getenv('FOUNDRY_MODEL_DEPLOYMENT_NAME',''))
    prompt=st.text_input('Prompt for model endpoint','Explain what rate limiting is in one sentence.')
    if st.button('Invoke model through token-aware APIM route',disabled=not(modelkey and model)):
        try:
            from .gateway import invoke_model
            result,tokens=invoke_model(prompt,modelkey,model)
            st.json(result)
            st.caption(f'APIM x-demo-tokens-consumed header: {tokens or "not returned"}')
        except Exception as exc: st.error(str(exc))
with e:
    st.markdown('**Illustrative chargeback** (reported tokens × example price rates; not Azure invoice amounts).')
    st.dataframe(db.usage(),width='stretch')
    st.markdown('**Governance audit events (local database, not tamper-proof)**')
    st.dataframe(db.events(),width='stretch')
    approved=[v['version'] for v in db.versions() if v['status']=='approved']
    retire=st.selectbox('Version to deprecate',approved) if approved else None
    if st.button('Mark version retired locally',disabled=not approved):
        try:
            db.retire(retire)
            st.success('Retired in local ledger. Run the APIM BLOCK command below and verify API returns HTTP 403.')
        except Exception as exc: st.error(str(exc))
    st.code('python scripts/configure_gateway.py --subscription "$AZURE_SUBSCRIPTION_ID" --resource-group "$RESOURCE_GROUP" --apim "$APIM_NAME" --agent "$FOUNDRY_AGENT_NAME" --state retired', language='bash')
    st.warning('The APIM gate applies to the whole agent API, not an individual version. Coordinate migration/routing and revocation separately.')
