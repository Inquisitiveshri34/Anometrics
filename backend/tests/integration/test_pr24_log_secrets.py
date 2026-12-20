"""No log line may contain a secret value."""

from __future__ import annotations

import pytest

from tests.helpers.mini import prepare_mini

SECRETS = {
    "JWT_SIGNING_KEY": "jwt-key-8f3a91c2d4e5-unique",
    "GOOGLE_ADS_REFRESH_TOKEN": "refresh-token-77aa31bb-unique",
    "MAIL_PASSWORD": "mail-password-c0ffee42-unique",
}


@pytest.mark.integration
def test_pipeline_output_never_contains_secret_values(tmp_path, cli, monkeypatch):
    from anometrics.core.config import get_settings

    manifest = prepare_mini(tmp_path)
    for name, value in SECRETS.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    try:
        outputs = [
            cli("pipeline", "--source", "dataset", "--manifest", manifest, "--as-of", day).output
            for day in ("2026-02-14", "2026-02-15")  # a Saturday and a Sunday (retention runs)
        ]
        outputs.append(cli("retention", "run", "--as-of", "2026-02-15").output)
    finally:
        get_settings.cache_clear()
    text = "\n".join(outputs)
    assert '"event"' in text, "expected JSON log lines in the output"
    for name, value in SECRETS.items():
        assert value not in text, f"{name} leaked into the output"
