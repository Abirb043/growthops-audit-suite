# GrowthOps Audit & Analytics Suite

[![CI](https://github.com/Abirb043/growthops-audit-suite/actions/workflows/ci.yml/badge.svg)](https://github.com/Abirb043/growthops-audit-suite/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero%20(stdlib)-22c55e)](#quick-start)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A computer-science-driven **IT Consulting & Digital Marketing Toolkit** built with zero external Python dependencies and a self-contained interactive web dashboard.

It bridges **technical IT consulting** (HTTP security headers, performance, HTML structure, accessibility) with **performance digital marketing** (technical SEO scoring, multi-touch attribution modeling, unit economics, budget optimization, and UTM governance).

---

## Why This Project Exists

Most marketing tools treat websites like black boxes, while most developer tools ignore revenue metrics. **GrowthOps Audit & Analytics Suite** gives IT consultants, growth engineers, and CS students a single, reproducible toolkit to:

1. **Audit any website or local HTML build** for technical SEO, security posture, and UX/accessibility—producing weighted scores (0–100) and a prioritized remediation roadmap.
2. **Model multi-touch marketing attribution** across customer journeys using five classic algorithms (First-Touch, Last-Touch, Linear, Time-Decay, and U-Shaped / Position-Based).
3. **Evaluate campaign unit economics** (CAC, LTV, LTV:CAC, ROAS, CPA, CTR, CVR, Payback Period, Break-Even ROAS) and simulate diminishing-returns budget reallocation.
4. **Deliver executive-ready reports** via CLI (JSON, CSV, HTML) and a modern, interactive browser dashboard—complete with a standardized UTM link builder.

---

## Architecture

```mermaid
flowchart LR
    A["Target URL / Local HTML"] --> B["Technical Auditor\n(growthops/auditor.py)"]
    C["Campaign & Journey CSVs\n(data/)"] --> D["Attribution & ROI Engine\n(growthops/analytics.py)"]
    B --> E["CLI Orchestrator\n(growthops/cli.py)"]
    D --> E
    E --> F["JSON / CSV Exports"]
    E --> G["Self-Contained HTML Report"]
    D --> H["Interactive Web Dashboard\n(dashboard/index.html)"]
    B --> H
```

---

## Key Features

### 1. Technical SEO, Security & UX Auditor (`growthops/auditor.py`)
- **SEO Checks:** `<title>` presence & length (30–60 chars), meta description (70–160 chars), canonical URL, viewport, robots directives, Open Graph tags, Twitter Cards, `JSON-LD` structured data, and `<h1>`–`<h6>` heading hierarchy.
- **Accessibility & Media:** Image `alt` attribute coverage, lazy-loading adoption (`loading="lazy"`), explicit `width`/`height` attributes (CLS prevention), `<html lang>`, and empty anchor detection.
- **IT Consulting & Security:** HTTPS enforcement, `Strict-Transport-Security` (HSTS), `Content-Security-Policy` (CSP), `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, TTFB latency check, and compression (`gzip`/`br`) detection.
- **Weighted Scoring & Action Plan:** Computes category scores (SEO, Security, UX/A11y, Overall) and ranks issues by **severity** (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`) and **effort/impact** for client consulting decks.

### 2. Multi-Touch Attribution & ROI Engine (`growthops/analytics.py`)
- **5 Attribution Models:**
  - `first_touch`: 100% credit to the discovery channel.
  - `last_touch`: 100% credit to the converting channel.
  - `linear`: Equal credit distributed across all touchpoints.
  - `time_decay`: Exponentially weighted toward conversion using a configurable half-life ($w = 0.5^{\Delta t / h}$).
  - `position_based`: U-shaped 40% / 20% / 40% split between first, middle, and last touches.
- **Unit Economics:** Calculates `CTR`, `CVR`, `CPC`, `CPA`, `ROAS`, `CAC`, `LTV`, `LTV:CAC`, `Payback Period`, and `Break-Even ROAS` per campaign and blended overall.
- **Budget Reallocation Simulator:** Models diminishing returns ($\sqrt{\text{spend}}$ response curve) to recommend shifting ad budget toward higher-efficiency channels.

### 3. Interactive Client Dashboard (`dashboard/index.html`)
Open directly in any browser—no build step, no server required:
- **Executive Audit Overview:** Score gauges, category breakdown, and filterable consulting action plan.
- **Attribution Model Lab:** Switch dynamically between all 5 attribution models and compare channel revenue share.
- **Unit Economics & ROI Simulator:** Interactive sliders for spend, CPC, CTR, CVR, AOV, gross margin, and retention months.
- **UTM Builder & Governance:** Generates clean, lowercase, GA4-ready tracking URLs with live validation and one-click copy.
- **Dark / Light Theme** toggle persisted in `localStorage`.

---

## Project Structure

```text
growthops-audit-suite/
├── .github/
│   └── workflows/
│       └── ci.yml              # Automated unittest workflow on push & PR
├── dashboard/
│   └── index.html              # Self-contained interactive web dashboard
├── data/
│   ├── sample_campaigns.csv    # Sample multi-channel paid & organic metrics
│   ├── sample_journeys.csv     # Sample multi-touch customer conversion paths
│   └── sample_site.html        # Sample landing page for instant offline audits
├── growthops/
│   ├── __init__.py
│   ├── analytics.py            # Attribution models, unit economics & optimizer
│   ├── auditor.py              # Technical SEO, security & UX HTML/HTTP auditor
│   ├── cli.py                  # Unified CLI entry point
│   └── reporter.py             # JSON, CSV, and self-contained HTML report writer
├── tests/
│   └── test_suite.py           # Comprehensive unit test suite (stdlib unittest)
├── .gitignore
├── LICENSE
└── README.md
```

---

## Quick Start

Requires **Python 3.9+**. No `pip install` needed.

### Run a Technical Audit on the Sample Landing Page
```bash
python -m growthops.cli audit data/sample_site.html --out reports/
```

### Run a Technical Audit on a Live URL
```bash
python -m growthops.cli audit https://example.com --out reports/
```

### Run Multi-Touch Attribution & Campaign ROI Analysis
```bash
python -m growthops.cli analyze \
  --journeys data/sample_journeys.csv \
  --campaigns data/sample_campaigns.csv \
  --budget 50000 \
  --out reports/
```

### Open the Interactive Dashboard
Simply open `dashboard/index.html` in your browser!

### Run the Test Suite
```bash
python -m unittest discover -s tests -v
```

---

## Sample Consulting Output

```text
=== GrowthOps Technical Audit ===
Target: data/sample_site.html
Overall Score : 64 / 100
  SEO         : 68 / 100
  UX & A11y   : 60 / 100
  Security    : N/A (local HTML file; run against live HTTPS URL for header audit)

Top Prioritized Fixes:
  [CRITICAL] Missing meta description (Impact: High | Effort: Low)
  [HIGH]     2 of 3 images missing alt text (Impact: High | Effort: Low)
  [HIGH]     Missing canonical URL link tag (Impact: Medium | Effort: Low)
  [MEDIUM]   No JSON-LD structured data detected (Impact: Medium | Effort: Medium)
```

---

## Consulting Use Cases

- **Client Onboarding Audits:** Run a 10-second baseline audit before a discovery call and walk through the generated HTML report.
- **Pre-Launch QA Gate:** Run `audit` in CI against staging builds to catch missing meta tags, broken heading structures, or unoptimized images.
- **Quarterly Marketing Reviews (QBRs):** Compare last-touch vs. U-shaped and time-decay attribution to defend upper-funnel SEO and content budgets.
- **Paid Media Optimization:** Use the ROI & break-even simulator to set target CPA/ROAS guardrails before scaling spend.

---

## License

MIT License — see [LICENSE](LICENSE) for details.
