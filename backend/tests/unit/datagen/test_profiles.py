"""Profile loading: clear errors for unknown names and bad parameters."""

from __future__ import annotations

import pytest

from anometrics.datagen.generator import generate
from anometrics.datagen.profiles import (
    GeneratorError,
    Profile,
    build_profile,
    load_profiles,
    resolve_profile,
)

PARAMS = {
    "base_impressions": 1000,
    "base_ctr": 0.03,
    "base_cpc": 5.0,
    "base_cvr": 0.05,
    "avg_order_value": 100,
    "daily_budget": 500,
}


def test_build_profile_applies_defaults() -> None:
    profile = build_profile("p", PARAMS)
    assert isinstance(profile, Profile)
    assert profile.trend_pct_per_30d == 0.0 and profile.noise_cv == 0.1


def test_unknown_profile_name_is_a_clear_error() -> None:
    profiles = load_profiles({"profiles": {"search_mid": PARAMS}})
    with pytest.raises(GeneratorError) as excinfo:
        resolve_profile({"code": "C1", "profile": "search_big"}, profiles)
    message = excinfo.value.message
    assert "C1" in message and "search_big" in message and "search_mid" in message


def test_campaign_without_profile_or_inline_parameters_is_rejected() -> None:
    with pytest.raises(GeneratorError, match="needs a 'profile'"):
        resolve_profile({"code": "C1"}, {})


def test_inline_parameters_work_without_a_named_profile() -> None:
    profile = resolve_profile({"code": "C1", **PARAMS}, {})
    assert profile.base_impressions == 1000


def test_missing_and_unknown_parameters_are_named() -> None:
    with pytest.raises(GeneratorError, match="base_cpc"):
        build_profile("p", {k: v for k, v in PARAMS.items() if k != "base_cpc"})
    with pytest.raises(GeneratorError, match="base_ctrr"):
        build_profile("p", {**PARAMS, "base_ctrr": 0.1})


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("base_ctr", 1.5),
        ("base_cvr", 0),
        ("daily_budget", -1),
        ("noise_cv", -0.1),
        ("base_cpc", "x"),
    ],
)
def test_out_of_range_values_are_rejected(key: str, value: object) -> None:
    with pytest.raises(GeneratorError, match=key):
        build_profile("p", {**PARAMS, key: value})


def test_generate_reports_unknown_profile_in_manifest() -> None:
    manifest = {
        "dataset_id": "t",
        "date_range": {"start": "2026-01-01", "end": "2026-01-03"},
        "generator": {
            "seed": 1,
            "days": 3,
            "profiles": {"a": PARAMS},
            "accounts": [{"code": "A", "campaigns": [{"code": "C1", "profile": "b"}]}],
        },
    }
    with pytest.raises(GeneratorError, match="unknown profile 'b'"):
        generate(manifest)
