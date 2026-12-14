import pytest
import subprocess

from governance_demo import foundry


def test_required_setting_rejects_missing_value(monkeypatch):
    monkeypatch.delenv('FOUNDRY_PROJECT_ENDPOINT', raising=False)

    with pytest.raises(ValueError, match='FOUNDRY_PROJECT_ENDPOINT'):
        foundry.required_setting('FOUNDRY_PROJECT_ENDPOINT')


def test_project_client_uses_bounded_cli_auth(monkeypatch):
    credential = object()
    captured = {}

    monkeypatch.setenv(
        'FOUNDRY_PROJECT_ENDPOINT',
        'https://example.services.ai.azure.com/api/projects/example',
    )
    monkeypatch.setattr(
        foundry, 'AzureCliCredential', lambda **kwargs: (captured.setdefault('credential', kwargs), credential)[1]
    )
    monkeypatch.setattr(
        foundry, 'AIProjectClient', lambda **kwargs: captured.setdefault('client', kwargs)
    )

    foundry.project_client()

    assert captured['credential'] == {'process_timeout': 15}
    assert captured['client']['credential'] is credential
    assert captured['client']['connection_timeout'] == 10
    assert captured['client']['read_timeout'] == 60


def test_subprocess_version_creation_returns_worker_version(monkeypatch):
    completed = subprocess.CompletedProcess(
        args=[],
        returncode=0,
        stdout='{"version": "2"}\n',
        stderr='',
    )
    monkeypatch.setattr(foundry.subprocess, 'run', lambda *args, **kwargs: completed)

    assert foundry.create_version_in_subprocess('instructions') == '2'


def test_subprocess_version_creation_reports_failure(monkeypatch):
    completed = subprocess.CompletedProcess(
        args=[],
        returncode=1,
        stdout='',
        stderr='Foundry access denied',
    )
    monkeypatch.setattr(foundry.subprocess, 'run', lambda *args, **kwargs: completed)

    with pytest.raises(RuntimeError, match='Foundry access denied'):
        foundry.create_version_in_subprocess('instructions')
