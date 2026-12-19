"""Campaign profiles: the numeric parameters of the generative model (spec §5.2)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from typing import Any

from anometrics.core.errors import AnometricsError

GENERATOR_INVALID = "GENERATOR_INVALID"


class GeneratorError(AnometricsError):
    """The generator block of a manifest cannot be used (clear message, exit code 1)."""

    code = GENERATOR_INVALID


@dataclass(frozen=True, slots=True)
class Profile:
    base_impressions: float
    base_ctr: float
    base_cpc: float
    base_cvr: float
    avg_order_value: float
    daily_budget: float
    noise_cv: float = 0.1
    cpc_noise_sd: float = 0.08
    trend_pct_per_30d: float = 0.0


_REQUIRED = (
    "base_impressions",
    "base_ctr",
    "base_cpc",
    "base_cvr",
    "avg_order_value",
    "daily_budget",
)
_NAMES = tuple(f.name for f in fields(Profile))


def build_profile(name: str, params: Mapping[str, Any]) -> Profile:
    """Create a `Profile` from a mapping, rejecting unknown or missing parameters."""
    unknown = sorted(set(params) - set(_NAMES))
    if unknown:
        raise GeneratorError(
            f"profile '{name}': unknown parameter(s) {', '.join(unknown)}; "
            f"allowed: {', '.join(_NAMES)}"
        )
    missing = [key for key in _REQUIRED if key not in params]
    if missing:
        raise GeneratorError(f"profile '{name}': missing parameter(s) {', '.join(missing)}")
    values: dict[str, float] = {}
    for key, value in params.items():
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise GeneratorError(f"profile '{name}': {key} must be a number, got {value!r}")
        values[key] = float(value)
    profile = Profile(**values)
    for key in ("base_impressions", "base_cpc", "avg_order_value", "daily_budget"):
        if getattr(profile, key) <= 0:
            raise GeneratorError(f"profile '{name}': {key} must be greater than 0")
    for key in ("base_ctr", "base_cvr"):
        if not 0 < getattr(profile, key) <= 1:
            raise GeneratorError(f"profile '{name}': {key} must be in (0, 1]")
    for key in ("noise_cv", "cpc_noise_sd"):
        if getattr(profile, key) < 0:
            raise GeneratorError(f"profile '{name}': {key} must not be negative")
    return profile


def load_profiles(generator: Mapping[str, Any]) -> dict[str, Profile]:
    """Load the named profiles of a `generator` block."""
    raw = generator.get("profiles") or {}
    if not isinstance(raw, Mapping):
        raise GeneratorError("generator.profiles must be a mapping of profile name to parameters")
    return {str(name): build_profile(str(name), params) for name, params in raw.items()}


def resolve_profile(campaign: Mapping[str, Any], profiles: Mapping[str, Profile]) -> Profile:
    """The profile of a campaign entry: its named `profile`, or inline parameters."""
    code = campaign.get("code", "?")
    name = campaign.get("profile")
    if name is not None:
        if name not in profiles:
            known = ", ".join(sorted(profiles)) or "none defined"
            raise GeneratorError(
                f"campaign '{code}': unknown profile '{name}' (known profiles: {known})"
            )
        return profiles[name]
    inline = {key: value for key, value in campaign.items() if key in _NAMES}
    if not inline:
        raise GeneratorError(f"campaign '{code}': needs a 'profile' name or inline parameters")
    return build_profile(f"{code} (inline)", inline)
