"""Write the API contract to `openapi/openapi.json` (run via `make api-client`)."""

from __future__ import annotations

import json
from pathlib import Path

from anometrics.core.config import get_settings
from anometrics.main import create_app

OUTPUT = Path(__file__).resolve().parents[2] / "openapi" / "openapi.json"


def main() -> None:
    get_settings.cache_clear()
    spec = create_app().openapi()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(spec, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    main()
