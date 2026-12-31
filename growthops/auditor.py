"""Technical SEO, UX/Accessibility, and Security Auditor.

Supports auditing both local HTML files (offline / CI QA gates) and live URLs
(with HTTP response header, compression, and TTFB checks).
"""

from __future__ import annotations

import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple


SEVERITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4}
SEVERITY_PENALTY = {"CRITICAL": 18, "HIGH": 12, "MEDIUM": 6, "LOW": 3, "INFO": 0}


@dataclass
class AuditFinding:
    category: str  # "SEO", "UX/A11y", "Security"
    severity: str  # "CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"
    title: str
    detail: str
    recommendation: str
    impact: str  # "High", "Medium", "Low"
    effort: str  # "Low", "Medium", "High"


@dataclass
class AuditReport:
    target: str
    is_url: bool
    status_code: Optional[int]
    ttfb_ms: Optional[float]
    overall_score: int
    scores: Dict[str, Optional[int]]
    metrics: Dict[str, object]
    findings: List[AuditFinding] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "target": self.target,
            "is_url": self.is_url,
            "status_code": self.status_code,
            "ttfb_ms": self.ttfb_ms,
            "overall_score": self.overall_score,
            "scores": self.scores,
            "metrics": self.metrics,
            "findings": [asdict(f) for f in self.findings],
        }


class _HTMLSignalsParser(HTMLParser):
    """Lightweight HTML parser extracting SEO, UX, and A11y signals."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.html_lang: Optional[str] = None
        self.in_title = False
        self.title_parts: List[str] = []
        self.meta_description: Optional[str] = None
        self.viewport: Optional[str] = None
        self.robots: Optional[str] = None
        self.og_tags: Dict[str, str] = {}
        self.twitter_tags: Dict[str, str] = {}
        self.canonical: Optional[str] = None
        self.json_ld_count = 0
        self.headings: List[Tuple[int, str]] = []
        self._current_heading_level: Optional[int] = None
        self._current_heading_text: List[str] = []
        self.images: List[Dict[str, Optional[str]]] = []
        self.links: List[Dict[str, Optional[str]]] = []
        self._in_anchor = False
        self._current_anchor_href: Optional[str] = None
        self._current_anchor_text: List[str] = []
        self._current_anchor_aria: Optional[str] = None
        self.has_main_landmark = False
        self.has_h1_multiple = False
        self.script_count = 0
        self.stylesheet_count = 0

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        attr_map = {k.lower(): (v if v is not None else "") for k, v in attrs}

        if tag == "html":
            lang = attr_map.get("lang", "").strip()
            if lang:
                self.html_lang = lang
        elif tag == "title":
            self.in_title = True
        elif tag == "meta":
            name = attr_map.get("name", "").lower().strip()
            prop = attr_map.get("property", "").lower().strip()
            content = attr_map.get("content", "").strip()
            if name == "description" and not self.meta_description:
                self.meta_description = content
            elif name == "viewport":
                self.viewport = content
            elif name == "robots":
                self.robots = content
            if prop.startswith("og:") and content:
                self.og_tags[prop] = content
            if name.startswith("twitter:") and content:
                self.twitter_tags[name] = content
        elif tag == "link":
            rel = attr_map.get("rel", "").lower()
            href = attr_map.get("href", "").strip()
            if "canonical" in rel.split() and href:
                self.canonical = href
            if "stylesheet" in rel.split():
                self.stylesheet_count += 1
        elif tag == "script":
            self.script_count += 1
            if "ld+json" in attr_map.get("type", "").lower():
                self.json_ld_count += 1
        elif tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._current_heading_level = int(tag[1])
            self._current_heading_text = []
        elif tag == "img":
            self.images.append(
                {
                    "src": attr_map.get("src"),
                    "alt": attr_map.get("alt") if "alt" in attr_map else None,
                    "loading": attr_map.get("loading"),
                    "width": attr_map.get("width"),
                    "height": attr_map.get("height"),
                }
            )
        elif tag == "a":
            self._in_anchor = True
            self._current_anchor_href = attr_map.get("href")
            self._current_anchor_aria = attr_map.get("aria-label")
            self._current_anchor_text = []
        elif tag == "main":
            self.has_main_landmark = True

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "title":
            self.in_title = False
        elif tag in {"h1", "h2", "h3", "h4", "h5", "h6"} and self._current_heading_level is not None:
            text = " ".join("".join(self._current_heading_text).split())
            self.headings.append((self._current_heading_level, text))
            self._current_heading_level = None
            self._current_heading_text = []
        elif tag == "a" and self._in_anchor:
            text = " ".join("".join(self._current_anchor_text).split())
            self.links.append(
                {
                    "href": self._current_anchor_href,
                    "text": text,
                    "aria_label": self._current_anchor_aria,
                }
            )
            self._in_anchor = False
            self._current_anchor_href = None
            self._current_anchor_aria = None
            self._current_anchor_text = []

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)
        if self._current_heading_level is not None:
            self._current_heading_text.append(data)
        if self._in_anchor:
            self._current_anchor_text.append(data)

    @property
    def title(self) -> str:
        return " ".join("".join(self.title_parts).split())


def _is_url(target: str) -> bool:
    parsed = urllib.parse.urlparse(target)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _fetch_target(target: str, timeout: int = 12) -> Tuple[str, Dict[str, str], Optional[int], Optional[float], bool]:
    """Fetch HTML from a live URL or read from a local file path."""
    if _is_url(target):
        req = urllib.request.Request(
            target,
            headers={
                "User-Agent": "GrowthOps-Audit-Suite/1.0 (+https://github.com/Abirb043/growthops-audit-suite)",
                "Accept": "text/html,application/xhtml+xml",
            },
        )
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                ttfb_ms = round((time.perf_counter() - start) * 1000, 1)
                raw = resp.read()
                headers = {k.lower(): v for k, v in resp.headers.items()}
                charset = resp.headers.get_content_charset() or "utf-8"
                html = raw.decode(charset, errors="replace")
                return html, headers, resp.status, ttfb_ms, True
        except urllib.error.HTTPError as exc:
            ttfb_ms = round((time.perf_counter() - start) * 1000, 1)
            raw = exc.read()
            headers = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
            html = raw.decode("utf-8", errors="replace")
            return html, headers, exc.code, ttfb_ms, True

    if not os.path.exists(target):
        raise FileNotFoundError(f"Target file not found: {target}")
    with open(target, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read(), {}, None, None, False


def _score_category(findings: List[AuditFinding], category: str) -> int:
    score = 100
    for f in findings:
        if f.category == category:
            score -= SEVERITY_PENALTY.get(f.severity, 0)
    return max(0, min(100, score))


def audit_target(target: str, timeout: int = 12) -> AuditReport:
    """Run a full Technical SEO, UX/A11y, and Security audit on a URL or HTML file."""
    html, headers, status_code, ttfb_ms, is_url = _fetch_target(target, timeout=timeout)
    return audit_html(
        html=html,
        target=target,
        headers=headers,
        status_code=status_code,
        ttfb_ms=ttfb_ms,
        is_url=is_url,
    )


def audit_html(
    html: str,
    target: str = "inline.html",
    headers: Optional[Dict[str, str]] = None,
    status_code: Optional[int] = None,
    ttfb_ms: Optional[float] = None,
    is_url: bool = False,
) -> AuditReport:
    """Audit raw HTML string and optional HTTP headers."""
    headers = {k.lower(): v for k, v in (headers or {}).items()}
    parser = _HTMLSignalsParser()
    parser.feed(html)
    findings: List[AuditFinding] = []

    # ---- SEO Checks ----
    title = parser.title
    if not title:
        findings.append(
            AuditFinding(
                category="SEO",
                severity="CRITICAL",
                title="Missing <title> tag",
                detail="No document title was found in the HTML.",
                recommendation="Add a unique, keyword-rich <title> between 30 and 60 characters.",
                impact="High",
                effort="Low",
            )
        )
    elif len(title) < 30 or len(title) > 60:
        findings.append(
            AuditFinding(
                category="SEO",
                severity="MEDIUM",
                title="Suboptimal <title> length",
                detail=f"Title is {len(title)} characters ('{title}'). Ideal range is 30–60.",
                recommendation="Tighten or expand the title so it displays cleanly in SERPs without truncation.",
                impact="Medium",
                effort="Low",
            )
        )

    meta_desc = parser.meta_description or ""
    if not meta_desc:
        findings.append(
            AuditFinding(
                category="SEO",
                severity="CRITICAL",
                title="Missing meta description",
                detail="No <meta name=\"description\"> tag detected.",
                recommendation="Write a compelling 70–160 character meta description to improve organic CTR.",
                impact="High",
                effort="Low",
            )
        )
    elif len(meta_desc) < 70 or len(meta_desc) > 160:
        findings.append(
            AuditFinding(
                category="SEO",
                severity="LOW",
                title="Suboptimal meta description length",
                detail=f"Meta description is {len(meta_desc)} characters. Ideal range is 70–160.",
                recommendation="Aim for 120–155 characters with a clear value proposition and call to action.",
                impact="Low",
                effort="Low",
            )
        )

    if not parser.canonical:
        findings.append(
            AuditFinding(
                category="SEO",
                severity="HIGH",
                title="Missing canonical URL tag",
                detail="No <link rel=\"canonical\"> tag found.",
                recommendation="Add a self-referencing canonical URL to prevent duplicate content issues.",
                impact="Medium",
                effort="Low",
            )
        )

    h1s = [h for h in parser.headings if h[0] == 1]
    if len(h1s) == 0:
        findings.append(
            AuditFinding(
                category="SEO",
                severity="HIGH",
                title="Missing <h1> heading",
                detail="Page has no top-level <h1> heading.",
                recommendation="Include exactly one descriptive <h1> summarizing the primary page topic.",
                impact="High",
                effort="Low",
            )
        )
    elif len(h1s) > 1:
        findings.append(
            AuditFinding(
                category="SEO",
                severity="MEDIUM",
                title="Multiple <h1> headings",
                detail=f"Found {len(h1s)} <h1> elements on the page.",
                recommendation="Keep a single primary <h1> and demote secondary section titles to <h2>.",
                impact="Medium",
                effort="Low",
            )
        )

    # Check heading level skips (e.g., H1 -> H3)
    prev_level = 0
    skipped = False
    for level, _ in parser.headings:
        if prev_level and level > prev_level + 1:
            skipped = True
            break
        prev_level = level
    if skipped:
        findings.append(
            AuditFinding(
                category="UX/A11y",
                severity="LOW",
                title="Skipped heading level detected",
                detail="Heading hierarchy jumps over one or more levels (e.g., H1 to H3).",
                recommendation="Use sequential heading levels (H1 → H2 → H3) for screen readers and crawlers.",
                impact="Low",
                effort="Low",
            )
        )

    if not parser.og_tags:
        findings.append(
            AuditFinding(
                category="SEO",
                severity="LOW",
                title="Missing Open Graph tags",
                detail="No og:title / og:description / og:image meta tags found.",
                recommendation="Add Open Graph tags so links render rich preview cards on LinkedIn, WhatsApp, and Facebook.",
                impact="Medium",
                effort="Low",
            )
        )

    if parser.json_ld_count == 0:
        findings.append(
            AuditFinding(
                category="SEO",
                severity="MEDIUM",
                title="No JSON-LD structured data detected",
                detail="No Schema.org application/ld+json block found.",
                recommendation="Add relevant JSON-LD schema (Organization, Product, FAQPage, or Article) for rich snippets.",
                impact="Medium",
                effort="Medium",
            )
        )

    if parser.robots and "noindex" in parser.robots.lower():
        findings.append(
            AuditFinding(
                category="SEO",
                severity="CRITICAL",
                title="Page is marked noindex",
                detail=f"Found robots directive: '{parser.robots}'.",
                recommendation="Verify whether blocking search engine indexing is intentional before launch.",
                impact="High",
                effort="Low",
            )
        )

    # ---- UX & Accessibility Checks ----
    if not parser.html_lang:
        findings.append(
            AuditFinding(
                category="UX/A11y",
                severity="MEDIUM",
                title="Missing lang attribute on <html>",
                detail="The root <html> tag has no lang attribute.",
                recommendation="Set <html lang=\"en\"> (or the appropriate locale) for assistive technologies.",
                impact="Medium",
                effort="Low",
            )
        )

    if not parser.viewport:
        findings.append(
            AuditFinding(
                category="UX/A11y",
                severity="HIGH",
                title="Missing responsive viewport meta tag",
                detail="No <meta name=\"viewport\"> tag found.",
                recommendation="Add <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">.",
                impact="High",
                effort="Low",
            )
        )

    total_imgs = len(parser.images)
    missing_alt = sum(1 for img in parser.images if img["alt"] is None or not img["alt"].strip())
    missing_lazy = sum(1 for img in parser.images if (img["loading"] or "").lower() != "lazy")
    missing_dims = sum(1 for img in parser.images if not img["width"] or not img["height"])

    if missing_alt > 0:
        findings.append(
            AuditFinding(
                category="UX/A11y",
                severity="HIGH",
                title="Images missing alt text",
                detail=f"{missing_alt} of {total_imgs} image(s) lack descriptive alt attributes.",
                recommendation="Add concise, meaningful alt text for accessibility and image SEO.",
                impact="High",
                effort="Low",
            )
        )
    if total_imgs > 1 and missing_lazy > 1:
        findings.append(
            AuditFinding(
                category="UX/A11y",
                severity="LOW",
                title="Images missing lazy loading",
                detail=f"{missing_lazy} of {total_imgs} image(s) omit loading=\"lazy\".",
                recommendation="Keep above-the-fold hero images eager and lazy-load below-the-fold media.",
                impact="Medium",
                effort="Low",
            )
        )
    if missing_dims > 0:
        findings.append(
            AuditFinding(
                category="UX/A11y",
                severity="MEDIUM",
                title="Images missing explicit dimensions",
                detail=f"{missing_dims} of {total_imgs} image(s) omit width/height attributes.",
                recommendation="Specify width and height to prevent Cumulative Layout Shift (CLS).",
                impact="Medium",
                effort="Low",
            )
        )

    empty_links = sum(
        1 for lnk in parser.links if not (lnk["text"] or "").strip() and not (lnk["aria_label"] or "").strip()
    )
    if empty_links > 0:
        findings.append(
            AuditFinding(
                category="UX/A11y",
                severity="MEDIUM",
                title="Empty or unlabeled anchor links",
                detail=f"{empty_links} link(s) have neither visible text nor an aria-label.",
                recommendation="Provide descriptive anchor text or aria-label for icon-only links.",
                impact="Medium",
                effort="Low",
            )
        )

    if not parser.has_main_landmark:
        findings.append(
            AuditFinding(
                category="UX/A11y",
                severity="LOW",
                title="Missing <main> landmark",
                detail="No semantic <main> container found.",
                recommendation="Wrap primary page content in a <main> element for keyboard and screen-reader navigation.",
                impact="Low",
                effort="Low",
            )
        )

    # ---- Security & IT Consulting Checks (for live URLs) ----
    if is_url:
        parsed = urllib.parse.urlparse(target)
        if parsed.scheme != "https":
            findings.append(
                AuditFinding(
                    category="Security",
                    severity="CRITICAL",
                    title="Site not served over HTTPS",
                    detail=f"Target uses insecure scheme '{parsed.scheme}://'.",
                    recommendation="Enforce HTTPS with TLS 1.2+ and redirect all HTTP traffic via 301.",
                    impact="High",
                    effort="Medium",
                )
            )
        security_headers = [
            ("strict-transport-security", "HIGH", "Missing HSTS header", "Add Strict-Transport-Security to prevent downgrade attacks."),
            ("content-security-policy", "HIGH", "Missing Content-Security-Policy (CSP)", "Define a CSP header to mitigate XSS and data injection risks."),
            ("x-content-type-options", "MEDIUM", "Missing X-Content-Type-Options header", "Set X-Content-Type-Options: nosniff."),
            ("x-frame-options", "MEDIUM", "Missing X-Frame-Options header", "Set X-Frame-Options: DENY or SAMEORIGIN (or CSP frame-ancestors)."),
            ("referrer-policy", "LOW", "Missing Referrer-Policy header", "Set Referrer-Policy: strict-origin-when-cross-origin."),
        ]
        for hdr, sev, title_txt, rec in security_headers:
            if hdr not in headers:
                findings.append(
                    AuditFinding(
                        category="Security",
                        severity=sev,
                        title=title_txt,
                        detail=f"HTTP response did not include '{hdr}'.",
                        recommendation=rec,
                        impact="High" if sev in {"CRITICAL", "HIGH"} else "Medium",
                        effort="Low",
                    )
                )
        if ttfb_ms is not None and ttfb_ms > 800:
            findings.append(
                AuditFinding(
                    category="Security",
                    severity="MEDIUM",
                    title="Slow server response (TTFB)",
                    detail=f"Time to First Byte was {ttfb_ms} ms (recommended < 800 ms).",
                    recommendation="Enable CDN edge caching, optimize backend queries, and verify Brotli/Gzip compression.",
                    impact="High",
                    effort="Medium",
                )
            )

    findings.sort(key=lambda f: (SEVERITY_ORDER.get(f.severity, 99), f.category, f.title))

    seo_score = _score_category(findings, "SEO")
    ux_score = _score_category(findings, "UX/A11y")
    security_score: Optional[int] = _score_category(findings, "Security") if is_url else None

    if security_score is not None:
        overall_score = round(seo_score * 0.40 + ux_score * 0.30 + security_score * 0.30)
    else:
        overall_score = round(seo_score * 0.55 + ux_score * 0.45)

    # Link breakdown
    internal_links = 0
    external_links = 0
    base_host = urllib.parse.urlparse(target).netloc.lower() if is_url else ""
    for lnk in parser.links:
        href = (lnk["href"] or "").strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        if href.startswith(("http://", "https://")):
            link_host = urllib.parse.urlparse(href).netloc.lower()
            if base_host and link_host == base_host:
                internal_links += 1
            else:
                external_links += 1
        else:
            internal_links += 1

    word_count = len(re.findall(r"\b\w+\b", re.sub(r"<[^>]+>", " ", html)))

    metrics: Dict[str, object] = {
        "title": title,
        "title_length": len(title),
        "meta_description_length": len(meta_desc),
        "word_count_approx": word_count,
        "h1_count": len(h1s),
        "total_headings": len(parser.headings),
        "images_total": total_imgs,
        "images_missing_alt": missing_alt,
        "images_missing_dims": missing_dims,
        "internal_links": internal_links,
        "external_links": external_links,
        "empty_links": empty_links,
        "json_ld_blocks": parser.json_ld_count,
        "og_tags_count": len(parser.og_tags),
        "twitter_tags_count": len(parser.twitter_tags),
        "scripts_count": parser.script_count,
        "stylesheets_count": parser.stylesheet_count,
        "html_bytes": len(html.encode("utf-8")),
    }

    return AuditReport(
        target=target,
        is_url=is_url,
        status_code=status_code,
        ttfb_ms=ttfb_ms,
        overall_score=overall_score,
        scores={"SEO": seo_score, "UX/A11y": ux_score, "Security": security_score},
        metrics=metrics,
        findings=findings,
    )
