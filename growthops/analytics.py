"""Marketing Attribution, Unit Economics, and Budget Optimization Engine.

Implements five multi-touch attribution models, core SaaS/e-commerce KPIs,
and a diminishing-returns budget reallocation simulator using Python stdlib.
"""

from __future__ import annotations

import csv
import math
from dataclasses import asdict, dataclass
from typing import Dict, List, Sequence, Tuple


ATTRIBUTION_MODELS = ("first_touch", "last_touch", "linear", "time_decay", "position_based")


@dataclass
class Journey:
    journey_id: str
    touchpoints: List[str]
    conversion_value: float
    days_ago: List[float]  # age of each touchpoint relative to conversion (0 = converting touch)


@dataclass
class CampaignRow:
    channel: str
    spend: float
    impressions: int
    clicks: int
    conversions: int
    revenue: float
    gross_margin: float = 0.70
    avg_retention_months: float = 12.0


@dataclass
class CampaignKPIs:
    channel: str
    spend: float
    impressions: int
    clicks: int
    conversions: int
    revenue: float
    ctr_pct: float
    cvr_pct: float
    cpc: float
    cpa: float
    roas: float
    cac: float
    ltv: float
    ltv_to_cac: float
    payback_months: float
    break_even_roas: float

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def load_journeys(csv_path: str) -> List[Journey]:
    """Load customer conversion journeys from CSV.

    Expected columns: journey_id,touchpoints,conversion_value[,days_ago]
    touchpoints are pipe-delimited (e.g. 'SEO|Paid Search|Email').
    """
    journeys: List[Journey] = []
    with open(csv_path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            raw_touches = (row.get("touchpoints") or "").strip()
            if not raw_touches:
                continue
            touchpoints = [t.strip() for t in raw_touches.split("|") if t.strip()]
            value = float(row.get("conversion_value", 0) or 0)
            raw_days = (row.get("days_ago") or "").strip()
            if raw_days:
                days = [float(d.strip()) for d in raw_days.split("|") if d.strip()]
            else:
                # Default to evenly spaced 3-day steps ending at 0
                n = len(touchpoints)
                days = [float((n - 1 - i) * 3) for i in range(n)]
            if len(days) != len(touchpoints):
                n = len(touchpoints)
                days = [float((n - 1 - i) * 3) for i in range(n)]
            journeys.append(
                Journey(
                    journey_id=(row.get("journey_id") or "").strip(),
                    touchpoints=touchpoints,
                    conversion_value=value,
                    days_ago=days,
                )
            )
    return journeys


def load_campaigns(csv_path: str) -> List[CampaignRow]:
    """Load channel campaign performance metrics from CSV."""
    rows: List[CampaignRow] = []
    with open(csv_path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            channel = (row.get("channel") or "").strip()
            if not channel:
                continue
            rows.append(
                CampaignRow(
                    channel=channel,
                    spend=float(row.get("spend", 0) or 0),
                    impressions=int(float(row.get("impressions", 0) or 0)),
                    clicks=int(float(row.get("clicks", 0) or 0)),
                    conversions=int(float(row.get("conversions", 0) or 0)),
                    revenue=float(row.get("revenue", 0) or 0),
                    gross_margin=float(row.get("gross_margin", 0.70) or 0.70),
                    avg_retention_months=float(row.get("avg_retention_months", 12.0) or 12.0),
                )
            )
    return rows


def _touchpoint_weights(journey: Journey, model: str, half_life_days: float = 7.0) -> List[float]:
    n = len(journey.touchpoints)
    if n == 0:
        return []
    if n == 1:
        return [1.0]

    if model == "first_touch":
        return [1.0] + [0.0] * (n - 1)
    if model == "last_touch":
        return [0.0] * (n - 1) + [1.0]
    if model == "linear":
        return [1.0 / n] * n
    if model == "time_decay":
        raw = [math.pow(0.5, max(0.0, d) / max(0.1, half_life_days)) for d in journey.days_ago]
        total = sum(raw) or 1.0
        return [w / total for w in raw]
    if model == "position_based":
        if n == 2:
            return [0.5, 0.5]
        mid_weight = 0.2 / (n - 2)
        return [0.4] + [mid_weight] * (n - 2) + [0.4]

    raise ValueError(f"Unsupported attribution model: {model}. Choose from {ATTRIBUTION_MODELS}.")


def compute_attribution(
    journeys: Sequence[Journey],
    model: str = "position_based",
    half_life_days: float = 7.0,
) -> Dict[str, Dict[str, float]]:
    """Attribute conversion value and fractional conversions per channel."""
    credits: Dict[str, Dict[str, float]] = {}
    for journey in journeys:
        weights = _touchpoint_weights(journey, model, half_life_days=half_life_days)
        for ch, w in zip(journey.touchpoints, weights):
            if ch not in credits:
                credits[ch] = {"conversions": 0.0, "revenue": 0.0}
            credits[ch]["conversions"] += w
            credits[ch]["revenue"] += w * journey.conversion_value

    total_rev = sum(v["revenue"] for v in credits.values()) or 1.0
    result: Dict[str, Dict[str, float]] = {}
    for ch, vals in sorted(credits.items(), key=lambda item: item[1]["revenue"], reverse=True):
        result[ch] = {
            "conversions": round(vals["conversions"], 2),
            "revenue": round(vals["revenue"], 2),
            "share_pct": round((vals["revenue"] / total_rev) * 100, 2),
        }
    return result


def compare_all_models(
    journeys: Sequence[Journey],
    half_life_days: float = 7.0,
) -> Dict[str, Dict[str, Dict[str, float]]]:
    """Run all five attribution models on the same journey dataset."""
    return {
        model: compute_attribution(journeys, model=model, half_life_days=half_life_days)
        for model in ATTRIBUTION_MODELS
    }


def _safe_div(num: float, den: float) -> float:
    return num / den if den else 0.0


def compute_campaign_kpis(row: CampaignRow) -> CampaignKPIs:
    """Calculate core digital marketing and SaaS/e-commerce unit economics."""
    ctr_pct = _safe_div(row.clicks, row.impressions) * 100
    cvr_pct = _safe_div(row.conversions, row.clicks) * 100
    cpc = _safe_div(row.spend, row.clicks)
    cpa = _safe_div(row.spend, row.conversions)
    roas = _safe_div(row.revenue, row.spend)
    cac = cpa
    aov = _safe_div(row.revenue, row.conversions)
    monthly_gross_profit = _safe_div(aov * row.gross_margin, max(1.0, row.avg_retention_months))
    ltv = aov * row.gross_margin
    ltv_to_cac = _safe_div(ltv, cac)
    payback_months = _safe_div(cac, monthly_gross_profit)
    break_even_roas = _safe_div(1.0, row.gross_margin)

    return CampaignKPIs(
        channel=row.channel,
        spend=round(row.spend, 2),
        impressions=row.impressions,
        clicks=row.clicks,
        conversions=row.conversions,
        revenue=round(row.revenue, 2),
        ctr_pct=round(ctr_pct, 2),
        cvr_pct=round(cvr_pct, 2),
        cpc=round(cpc, 2),
        cpa=round(cpa, 2),
        roas=round(roas, 2),
        cac=round(cac, 2),
        ltv=round(ltv, 2),
        ltv_to_cac=round(ltv_to_cac, 2),
        payback_months=round(payback_months, 2),
        break_even_roas=round(break_even_roas, 2),
    )


def optimize_budget(
    campaigns: Sequence[CampaignRow],
    total_budget: float,
    min_share: float = 0.05,
    max_share: float = 0.55,
) -> Tuple[List[Dict[str, object]], float]:
    """Allocate total_budget across channels under a sqrt diminishing-returns model.

    For R_i(s) = k_i * sqrt(s) where k_i = current_rev_i / sqrt(current_spend_i),
    the unconstrained optimum allocates s_i proportional to k_i^2. We enforce
    min_share and max_share guardrails via iterative clipping & renormalization.
    """
    active = [c for c in campaigns if c.spend > 0 and c.revenue > 0]
    if not active or total_budget <= 0:
        return [], 0.0

    scores = {c.channel: (c.revenue ** 2) / c.spend for c in active}
    n = len(active)
    min_b = total_budget * min_share
    max_b = total_budget * max_share
    if min_b * n > total_budget:
        min_b = total_budget / n
    if max_b * n < total_budget:
        max_b = total_budget / n

    locked: Dict[str, float] = {}
    remaining_channels = [c.channel for c in active]
    remaining_budget = total_budget

    for _ in range(n):
        if not remaining_channels:
            break
        score_sum = sum(scores[ch] for ch in remaining_channels) or 1.0
        changed = False
        for ch in list(remaining_channels):
            alloc = remaining_budget * (scores[ch] / score_sum)
            if alloc < min_b:
                locked[ch] = min_b
                remaining_budget -= min_b
                remaining_channels.remove(ch)
                changed = True
            elif alloc > max_b:
                locked[ch] = max_b
                remaining_budget -= max_b
                remaining_channels.remove(ch)
                changed = True
        if not changed:
            for ch in remaining_channels:
                locked[ch] = remaining_budget * (scores[ch] / score_sum)
            break

    plan: List[Dict[str, object]] = []
    projected_total_rev = 0.0
    for c in active:
        k = c.revenue / math.sqrt(c.spend)
        rec_spend = round(locked.get(c.channel, total_budget / n), 2)
        proj_rev = round(k * math.sqrt(rec_spend), 2)
        projected_total_rev += proj_rev
        delta = round(rec_spend - c.spend, 2)
        plan.append(
            {
                "channel": c.channel,
                "current_spend": round(c.spend, 2),
                "recommended_spend": rec_spend,
                "delta": delta,
                "projected_revenue": proj_rev,
                "projected_roas": round(_safe_div(proj_rev, rec_spend), 2),
            }
        )

    plan.sort(key=lambda item: float(item["recommended_spend"]), reverse=True)
    return plan, round(projected_total_rev, 2)
