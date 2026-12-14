"""Calls to Microsoft Foundry Agent Service SDK 2.x."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import PromptAgentDefinition
from azure.identity import AzureCliCredential


def project_client():
    endpoint = required_setting('FOUNDRY_PROJECT_ENDPOINT')
    return AIProjectClient(
        endpoint=endpoint,
        credential=AzureCliCredential(process_timeout=15),
        connection_timeout=10,
        read_timeout=60,
        retry_total=1,
        retry_connect=1,
        retry_read=1,
    )


def required_setting(name):
    value = os.getenv(name, '').strip()
    if not value or 'YOUR_' in value:
        raise ValueError(
            f'{name} is not configured. Update .env and restart Streamlit.'
        )
    return value


def create_version(instructions):
    project=project_client()
    agent=project.agents.create_version(
        agent_name=os.getenv('FOUNDRY_AGENT_NAME','governed-support-agent'),
        definition=PromptAgentDefinition(
            model=required_setting('FOUNDRY_MODEL_DEPLOYMENT_NAME'),
            instructions=instructions,
        ),
    )
    return str(agent.version)


def create_version_in_subprocess(instructions):
    payload = json.dumps({'instructions': instructions})
    try:
        result = subprocess.run(
            [sys.executable, '-m', 'governance_demo.foundry'],
            input=payload,
            text=True,
            capture_output=True,
            timeout=90,
            check=False,
            env=os.environ.copy(),
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(
            'Foundry did not respond within 90 seconds. Verify connectivity, Azure login, and project RBAC.'
        ) from exc

    if result.returncode:
        message = result.stderr.strip() or 'The Foundry worker exited unexpectedly.'
        raise RuntimeError(message)

    try:
        response = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f'The Foundry worker returned invalid output: {result.stdout[:500]}') from exc
    return str(response['version'])


def start_version_creation(instructions):
    job_dir = tempfile.mkdtemp(prefix='foundry-version-')
    input_path = os.path.join(job_dir, 'request.json')
    stdout_path = os.path.join(job_dir, 'stdout.json')
    stderr_path = os.path.join(job_dir, 'stderr.txt')
    with open(input_path, 'w', encoding='utf-8') as request:
        json.dump({'instructions': instructions}, request)

    with (
        open(input_path, encoding='utf-8') as stdin,
        open(stdout_path, 'w', encoding='utf-8') as stdout,
        open(stderr_path, 'w', encoding='utf-8') as stderr,
    ):
        process = subprocess.Popen(
            [sys.executable, '-m', 'governance_demo.foundry'],
            stdin=stdin,
            stdout=stdout,
            stderr=stderr,
            env=os.environ.copy(),
            start_new_session=True,
        )

    return {
        'pid': process.pid,
        'started_at': time.monotonic(),
        'job_dir': job_dir,
        'stdout_path': stdout_path,
        'stderr_path': stderr_path,
    }


def finish_version_creation(job):
    try:
        finished_pid, _ = os.waitpid(job['pid'], os.WNOHANG)
    except ChildProcessError:
        finished_pid = job['pid']

    if finished_pid == 0:
        raise RuntimeError('The Foundry worker is still running.')

    with open(job['stdout_path'], encoding='utf-8') as output:
        stdout = output.read()
    with open(job['stderr_path'], encoding='utf-8') as error:
        stderr = error.read()

    shutil.rmtree(job['job_dir'], ignore_errors=True)
    if stderr:
        raise RuntimeError(
            stderr.strip() or 'The Foundry worker exited unexpectedly.'
        )

    try:
        response = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f'The Foundry worker returned invalid output: {stdout[:500]}'
        ) from exc
    return str(response['version'])


def invoke_agent(question):
    """Invokes the agent's currently selected route. Portal routing must match approved version."""
    project=project_client()
    client=project.get_openai_client(agent_name=os.getenv('FOUNDRY_AGENT_NAME','governed-support-agent'))
    response=client.responses.create(input=question)
    usage=getattr(response,'usage',None)
    return (response.output_text or '',
            int(getattr(usage,'input_tokens',0) or 0),
            int(getattr(usage,'output_tokens',0) or 0))


if __name__ == '__main__':
    request = json.load(sys.stdin)
    print(json.dumps({'version': create_version(request['instructions'])}))
