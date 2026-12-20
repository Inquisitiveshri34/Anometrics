"""Static checks on the deploy workflow and Cloud Run files (string checks, no cloud access)."""

from __future__ import annotations

from tests.helpers.db import REPO_ROOT

DEPLOY_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "deploy.yml"


def test_deploy_workflow_has_no_service_account_key() -> None:
    text = DEPLOY_WORKFLOW.read_text()
    assert "credentials_json" not in text
    assert "workload_identity_provider" in text
    assert "id-token: write" in text


def test_cloud_run_files_do_not_embed_secret_values() -> None:
    for path in (REPO_ROOT / "deploy" / "cloudrun").glob("*.yaml"):
        text = path.read_text()
        assert "secretKeyRef" in text or "migrate" in path.name or "web" in path.name, path.name
        assert "password=" not in text.lower(), path.name
