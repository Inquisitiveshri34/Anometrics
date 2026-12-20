"""Seeded synthetic data generator (spec §5.3). Rows stay in memory; `writer` saves them."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from anometrics.core.rolling import is_rolling, resolve_rolling
from anometrics.datagen.injection import DayMetrics, apply_anomaly
from anometrics.datagen.lag import revealed_conversions
from anometrics.datagen.profiles import GeneratorError, Profile, load_profiles, resolve_profile

BUDGET_CAP_FACTOR = 2.0
CTR_NOISE_SD = 0.05
VALUE_NOISE_SD = 0.2
DEFAULT_LAG_PROFILE = (1.0,)


@dataclass(frozen=True, slots=True)
class GeneratedRow:
    account: str
    campaign: str
    campaign_name: str
    campaign_status: str
    metric_date: date
    impressions: int
    clicks: int
    cost: float
    conversions: int
    conversion_value: float
    revealed: tuple[float, float, float, float]


@dataclass(frozen=True, slots=True)
class GeneratedDataset:
    dataset_id: str
    manifest: dict[str, Any]
    rows: list[GeneratedRow]
    anomalies: list[dict[str, Any]]


def _as_date(value: Any, where: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise GeneratorError(f"{where}: '{value}' is not a YYYY-MM-DD date") from exc


def read_manifest(path: Path) -> dict[str, Any]:
    """Read a manifest YAML file as a plain dict (dates stay `date` objects)."""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise GeneratorError(f"cannot read manifest {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise GeneratorError(f"manifest {path} is not a YAML mapping")
    return data


def _lognormal(rng: np.random.Generator, cv: float, size: int) -> np.ndarray[Any, Any]:
    """Noise with mean 1 and coefficient of variation `cv`."""
    sigma = math.sqrt(math.log1p(cv * cv))
    return rng.lognormal(-0.5 * sigma * sigma, sigma, size)


def _campaign_days(
    rng: np.random.Generator,
    profile: Profile,
    start: date,
    days: int,
    weekday_multipliers: Sequence[float],
) -> list[DayMetrics]:
    dates = [start + timedelta(days=i) for i in range(days)]
    trend = np.maximum(0.0, 1 + profile.trend_pct_per_30d / 100 * np.arange(days) / 30)
    weekday = np.array([weekday_multipliers[d.weekday()] for d in dates])
    impressions = np.rint(
        profile.base_impressions * trend * weekday * _lognormal(rng, profile.noise_cv, days)
    ).astype(np.int64)
    ctr = np.minimum(1.0, profile.base_ctr * _lognormal(rng, CTR_NOISE_SD, days))
    clicks = rng.binomial(impressions, ctr)
    cpc = profile.base_cpc * _lognormal(rng, profile.cpc_noise_sd, days)
    cost = np.minimum(clicks * cpc, BUDGET_CAP_FACTOR * profile.daily_budget)
    conversions = rng.binomial(clicks, min(1.0, profile.base_cvr))
    value = conversions * profile.avg_order_value * _lognormal(rng, VALUE_NOISE_SD, days)
    return [
        DayMetrics(
            metric_date=dates[i],
            impressions=int(impressions[i]),
            clicks=int(clicks[i]),
            cost=float(cost[i]),
            conversions=int(conversions[i]),
            conversion_value=float(value[i]),
        )
        for i in range(days)
    ]


def _normalise_anomalies(
    manifest: Mapping[str, Any], pairs: set[tuple[str, str]], first: date, last: date
) -> list[dict[str, Any]]:
    anomalies: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(manifest.get("injected_anomalies") or []):
        where = f"injected_anomalies[{index}]"
        anomaly = dict(raw)
        for key in ("id", "account", "campaign", "type", "start", "expected_metrics"):
            if key not in anomaly:
                raise GeneratorError(f"{where}: required field '{key}' is missing")
        if anomaly["id"] in seen:
            raise GeneratorError(f"{where}: duplicate id '{anomaly['id']}'")
        seen.add(anomaly["id"])
        if (anomaly["account"], anomaly["campaign"]) not in pairs:
            raise GeneratorError(
                f"{where}: {anomaly['account']}/{anomaly['campaign']} is not in generator.accounts"
            )
        anomaly["start"] = _as_date(anomaly["start"], f"{where}.start")
        duration = anomaly.get("duration_days", 1)
        if not isinstance(duration, int) or duration < 1:
            raise GeneratorError(f"{where}.duration_days must be a whole number >= 1")
        end = anomaly["start"] + timedelta(days=duration - 1)
        if not first <= anomaly["start"] <= last or end > last:
            raise GeneratorError(f"{where}: {anomaly['start']}..{end} is outside {first}..{last}")
        anomalies.append(anomaly)
    return anomalies


def generate(manifest: Mapping[str, Any], today: date | None = None) -> GeneratedDataset:
    """Generate all rows of a synthetic manifest. Same manifest (and seed) -> same rows.

    A rolling manifest is resolved for `today` (default: the local date) first, so the same day
    always gives the same rows.
    """
    if is_rolling(dict(manifest)):
        try:
            manifest = resolve_rolling(dict(manifest), today or date.today())
        except ValueError as exc:
            raise GeneratorError(str(exc)) from exc
    generator = manifest.get("generator")
    if not isinstance(generator, Mapping):
        raise GeneratorError("manifest has no generator block")
    for key in ("seed", "days"):
        if not isinstance(generator.get(key), int):
            raise GeneratorError(f"generator.{key} is required and must be a whole number")
    days: int = generator["days"]
    seed: int = generator["seed"]
    date_range = manifest.get("date_range") or {}
    first = _as_date(date_range.get("start"), "date_range.start")
    last = _as_date(date_range.get("end"), "date_range.end")
    if (last - first).days + 1 != days:
        raise GeneratorError(
            f"generator.days is {days} but date_range {first}..{last} has "
            f"{(last - first).days + 1} days"
        )
    weekday_multipliers = generator.get("weekday_multipliers") or [1.0] * 7
    if len(weekday_multipliers) != 7:
        raise GeneratorError("generator.weekday_multipliers needs exactly 7 values (Mon..Sun)")
    lag_profile = generator.get("lag_profile") or DEFAULT_LAG_PROFILE
    if not 1 <= len(lag_profile) <= 4:
        raise GeneratorError("generator.lag_profile needs 1 to 4 values")
    profiles = load_profiles(generator)

    plans: list[tuple[str, dict[str, Any], Profile]] = []
    for account in generator.get("accounts") or []:
        for campaign in account.get("campaigns") or []:
            plans.append((account["code"], campaign, resolve_profile(campaign, profiles)))
    if not plans:
        raise GeneratorError("generator.accounts lists no campaigns")
    pairs = {(account, campaign["code"]) for account, campaign, _ in plans}
    anomalies = _normalise_anomalies(manifest, pairs, first, last)

    rng = np.random.Generator(np.random.PCG64(seed))
    rows: list[GeneratedRow] = []
    for account, campaign, profile in plans:
        series = _campaign_days(rng, profile, first, days, weekday_multipliers)
        for anomaly in anomalies:
            if (anomaly["account"], anomaly["campaign"]) == (account, campaign["code"]):
                apply_anomaly(series, anomaly, last)
        for day in series:
            rows.append(
                GeneratedRow(
                    account=account,
                    campaign=campaign["code"],
                    campaign_name=str(campaign.get("name") or campaign["code"]),
                    campaign_status="ENABLED",
                    metric_date=day.metric_date,
                    impressions=day.impressions,
                    clicks=day.clicks,
                    cost=day.cost,
                    conversions=day.conversions,
                    conversion_value=day.conversion_value,
                    revealed=revealed_conversions(day.conversions, lag_profile),
                )
            )
    return GeneratedDataset(
        dataset_id=str(manifest.get("dataset_id", "")),
        manifest=dict(manifest),
        rows=rows,
        anomalies=anomalies,
    )
