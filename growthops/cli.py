"""Command-line interface for GrowthOps Audit & Analytics Suite."""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from growthops.analytics import (
    compare_all_models,
    compute_campaign_kpis,
    load_campaigns,
    load_journeys,
    optimize_budget,
)
from growthops.auditor import audit_target
from growthops.reporter import write_analytics_reports, write_audit_reports


def _cmd_audit(args: argparse.Namespace) -> int:
    report = audit_target(args.target, timeout=args.timeout)
    print(f"\n=== GrowthOps Technical Audit ===")
    print(f"Target        : {report.target}")
    print(f"Overall Score : {report.overall_score} / 100")
    print(f"  SEO         : {report.scores['SEO']} / 100")
    print(f"  UX & A11y   : {report.scores['UX/A11y']} / 100")
    sec = report.scores["Security"]
    print(f"  Security    : {f'{sec} / 100' if sec is not None else 'N/A (local HTML file)'}")
    if report.ttfb_ms is not None:
        print(f"  TTFB        : {report.ttfb_ms} ms")

    if report.findings:
        print("\nTop Prioritized Fixes:")
        for f in report.findings[: args.limit]:
            print(f"  [{f.severity:<8}] {f.title} (Impact: {f.impact} | Effort: {f.effort})")
    else:
        print("\nNo issues detected!")

    if args.out:
        paths = write_audit_reports(report, args.out)
        print(f"\nSaved reports:")
        for kind, path in paths.items():
            print(f"  {kind.upper():<4}: {path}")
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    journeys = load_journeys(args.journeys) if args.journeys else []
    campaigns = load_campaigns(args.campaigns) if args.campaigns else []

    if not journeys and not campaigns:
        print("Error: provide at least one of --journeys or --campaigns.", file=sys.stderr)
        return 1

    attribution = compare_all_models(journeys, half_life_days=args.half_life) if journeys else {}
    kpis = [compute_campaign_kpis(c) for c in campaigns]
    budget = args.budget if args.budget is not None else sum(c.spend for c in campaigns)
    budget_plan, projected_rev = optimize_budget(campaigns, total_budget=budget) if campaigns else ([], 0.0)

    print("\n=== GrowthOps Marketing Analytics ===")
    if attribution:
        print(f"\nPosition-Based (U-Shaped) Attribution ({len(journeys)} journeys):")
        for ch, vals in attribution["position_based"].items():
            print(f"  {ch:<18} | Rev: ${vals['revenue']:>10,.2f} | Share: {vals['share_pct']:>5.1f}% | Conv: {vals['conversions']:>5.2f}")

    if kpis:
        print("\nCampaign Unit Economics:")
        print(f"  {'Channel':<18} {'Spend':>10} {'Revenue':>10} {'ROAS':>6} {'CAC':>8} {'LTV:CAC':>8}")
        for k in kpis:
            print(f"  {k.channel:<18} ${k.spend:>9,.0f} ${k.revenue:>9,.0f} {k.roas:>5.2f}x ${k.cac:>7,.0f} {k.ltv_to_cac:>7.2f}x")

    if budget_plan:
        print(f"\nRecommended Budget Reallocation (Total: ${budget:,.0f} | Projected Rev: ${projected_rev:,.0f}):")
        for row in budget_plan:
            sign = "+" if row["delta"] >= 0 else ""
            print(f"  {row['channel']:<18} | ${row['current_spend']:>8,.0f} -> ${row['recommended_spend']:>8,.0f} ({sign}${row['delta']:,.0f}) | Proj ROAS: {row['projected_roas']:.2f}x")

    if args.out:
        paths = write_analytics_reports(attribution, kpis, budget_plan, projected_rev, args.out)
        print(f"\nSaved reports:")
        for kind, path in paths.items():
            print(f"  {kind.upper():<10}: {path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="growthops",
        description="IT Consulting & Digital Marketing Audit and Analytics Suite",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="Audit a live URL or local HTML file for SEO, UX/A11y, and Security")
    p_audit.add_argument("target", help="URL (https://...) or local HTML file path")
    p_audit.add_argument("--out", help="Directory to export JSON, CSV, and HTML reports")
    p_audit.add_argument("--timeout", type=int, default=12, help="HTTP request timeout in seconds")
    p_audit.add_argument("--limit", type=int, default=10, help="Max findings to print to console")
    p_audit.set_defaults(func=_cmd_audit)

    p_analyze = sub.add_parser("analyze", help="Run multi-touch attribution, KPI analysis, and budget optimization")
    p_analyze.add_argument("--journeys", help="Path to multi-touch customer journeys CSV")
    p_analyze.add_argument("--campaigns", help="Path to campaign performance CSV")
    p_analyze.add_argument("--budget", type=float, default=None, help="Total budget for optimization simulator")
    p_analyze.add_argument("--half-life", type=float, default=7.0, help="Half-life in days for time-decay attribution")
    p_analyze.add_argument("--out", help="Directory to export JSON and CSV reports")
    p_analyze.set_defaults(func=_cmd_analyze)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
