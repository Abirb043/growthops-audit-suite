"""Export helpers for JSON, CSV, and self-contained HTML client reports."""

from __future__ import annotations

import csv
import html
import json
import os
from datetime import datetime, timezone
from typing import Dict, List, Sequence

from growthops.analytics import CampaignKPIs
from growthops.auditor import AuditReport


def _ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def write_audit_reports(report: AuditReport, out_dir: str) -> Dict[str, str]:
    """Write JSON, CSV, and executive HTML report files for an AuditReport."""
    _ensure_dir(out_dir)
    json_path = os.path.join(out_dir, "audit_report.json")
    csv_path = os.path.join(out_dir, "audit_findings.csv")
    html_path = os.path.join(out_dir, "audit_report.html")

    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(report.to_dict(), fh, indent=2)

    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["category", "severity", "title", "detail", "recommendation", "impact", "effort"])
        for f in report.findings:
            writer.writerow([f.category, f.severity, f.title, f.detail, f.recommendation, f.impact, f.effort])

    badge_colors = {
        "CRITICAL": "#dc2626",
        "HIGH": "#ea580c",
        "MEDIUM": "#ca8a04",
        "LOW": "#2563eb",
        "INFO": "#475569",
    }

    rows_html = "\n".join(
        f"""
        <tr>
          <td><span class="badge" style="background:{badge_colors.get(f.severity, '#475569')}">{html.escape(f.severity)}</span></td>
          <td>{html.escape(f.category)}</td>
          <td><strong>{html.escape(f.title)}</strong><div class="muted">{html.escape(f.detail)}</div></td>
          <td>{html.escape(f.recommendation)}</td>
          <td>{html.escape(f.impact)} / {html.escape(f.effort)}</td>
        </tr>"""
        for f in report.findings
    ) or '<tr><td colspan="5">No issues detected! Excellent baseline health.</td></tr>'

    def score_card(label: str, val: int | None) -> str:
        display = f"{val}/100" if val is not None else "N/A"
        color = "#16a34a" if (val is not None and val >= 80) else ("#ca8a04" if (val is not None and val >= 60) else "#dc2626")
        if val is None:
            color = "#64748b"
        return f"""
        <div class="card">
          <div class="card-label">{html.escape(label)}</div>
          <div class="card-score" style="color:{color}">{display}</div>
        </div>"""

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>GrowthOps Audit Report — {html.escape(report.target)}</title>
  <style>
    body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 32px; }}
    .container {{ max-width: 1120px; margin: 0 auto; }}
    header {{ display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 12px; margin-bottom: 24px; }}
    h1 {{ margin: 0; font-size: 1.75rem; }}
    .meta {{ color: #94a3b8; font-size: 0.9rem; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; margin-bottom: 28px; }}
    .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 18px; }}
    .card-label {{ color: #94a3b8; font-size: 0.85rem; margin-bottom: 6px; }}
    .card-score {{ font-size: 1.9rem; font-weight: 700; }}
    table {{ width: 100%; border-collapse: collapse; background: #1e293b; border-radius: 12px; overflow: hidden; border: 1px solid #334155; }}
    th, td {{ text-align: left; padding: 12px 14px; border-bottom: 1px solid #334155; vertical-align: top; font-size: 0.92rem; }}
    th {{ background: #0f172a; color: #94a3b8; font-weight: 600; }}
    .badge {{ color: #fff; font-size: 0.72rem; font-weight: 700; padding: 3px 8px; border-radius: 999px; display: inline-block; }}
    .muted {{ color: #94a3b8; font-size: 0.82rem; margin-top: 4px; }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>GrowthOps Technical Audit Report</h1>
        <div class="meta">Target: <code>{html.escape(report.target)}</code></div>
      </div>
      <div class="meta">Generated {ts}</div>
    </header>
    <div class="grid">
      {score_card("Overall Score", report.overall_score)}
      {score_card("Technical SEO", report.scores.get("SEO"))}
      {score_card("UX & Accessibility", report.scores.get("UX/A11y"))}
      {score_card("Security Headers", report.scores.get("Security"))}
    </div>
    <table>
      <thead>
        <tr>
          <th>Severity</th>
          <th>Category</th>
          <th>Finding</th>
          <th>Recommendation</th>
          <th>Impact / Effort</th>
        </tr>
      </thead>
      <tbody>
        {rows_html}
      </tbody>
    </table>
  </div>
</body>
</html>"""
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(doc)

    return {"json": json_path, "csv": csv_path, "html": html_path}


def write_analytics_reports(
    attribution: Dict[str, Dict[str, Dict[str, float]]],
    kpis: Sequence[CampaignKPIs],
    budget_plan: List[Dict[str, object]],
    projected_revenue: float,
    out_dir: str,
) -> Dict[str, str]:
    """Write JSON and CSV reports for attribution models, KPIs, and budget optimization."""
    _ensure_dir(out_dir)
    json_path = os.path.join(out_dir, "analytics_report.json")
    kpi_csv = os.path.join(out_dir, "campaign_kpis.csv")
    budget_csv = os.path.join(out_dir, "budget_plan.csv")

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "attribution_models": attribution,
        "campaign_kpis": [k.to_dict() for k in kpis],
        "budget_optimization": {
            "projected_total_revenue": projected_revenue,
            "plan": budget_plan,
        },
    }
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)

    if kpis:
        with open(kpi_csv, "w", encoding="utf-8", newline="") as fh:
            fields = list(kpis[0].to_dict().keys())
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            for k in kpis:
                writer.writerow(k.to_dict())

    if budget_plan:
        with open(budget_csv, "w", encoding="utf-8", newline="") as fh:
            fields = list(budget_plan[0].keys())
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(budget_plan)

    return {"json": json_path, "kpis_csv": kpi_csv, "budget_csv": budget_csv}
