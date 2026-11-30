#!/usr/bin/env python3
"""Generate an animated GitHub telemetry SVG from public profile and contribution data."""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import urllib.request
from xml.sax.saxutils import escape

USERNAME = os.environ.get("GITHUB_USERNAME", "manojkumarv2508-cmyk")
OUTPUT_PATH = os.environ.get(
    "OUTPUT_PATH",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "telemetry.svg"),
)

QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        name
        stargazerCount
        forkCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalRepositoryContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
  }
}
"""

DEFAULT_COLORS = {
    "Python": "#3B82F6",
    "TypeScript": "#38BDF8",
    "JavaScript": "#FACC15",
    "Dart": "#22D3EE",
    "HTML": "#FB7185",
    "CSS": "#A78BFA",
    "PLpgSQL": "#34D399",
}


def fetch_github_data(token: str) -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "profile-telemetry-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL errors: {data['errors']}")
    return data["data"]["user"]


def compute_metrics(user: dict) -> dict:
    repos = user["repositories"]["nodes"]
    total_public_repos = user["repositories"]["totalCount"]
    total_stars = sum(r["stargazerCount"] for r in repos)
    contrib = user["contributionsCollection"]
    total_contributions = contrib["contributionCalendar"]["totalContributions"]
    total_commits = contrib["totalCommitContributions"]

    # Repo-weighted language footprint so asset-heavy repos don't hide multi-stack breadth
    lang_weights: dict[str, float] = {}
    lang_colors: dict[str, str] = {}
    for repo in repos:
        edges = repo.get("languages", {}).get("edges", [])
        repo_total = sum(e["size"] for e in edges)
        if repo_total <= 0:
            continue
        for edge in edges:
            name = edge["node"]["name"]
            color = DEFAULT_COLORS.get(name, edge["node"].get("color") or "#60A5FA")
            lang_colors[name] = color
            lang_weights[name] = lang_weights.get(name, 0.0) + (edge["size"] / repo_total)

    total_weight = sum(lang_weights.values()) or 1.0
    sorted_langs = sorted(lang_weights.items(), key=lambda item: -item[1])
    top_langs = []
    for name, weight in sorted_langs[:5]:
        pct = (weight / total_weight) * 100.0
        top_langs.append({"name": name, "pct": pct, "color": lang_colors.get(name, "#38BDF8")})

    # Last 26 weeks of contribution totals
    weeks = contrib["contributionCalendar"]["weeks"][-26:]
    weekly_totals = [sum(day["contributionCount"] for day in w["contributionDays"]) for w in weeks]
    while len(weekly_totals) < 26:
        weekly_totals.insert(0, 0)

    return {
        "public_repos": total_public_repos,
        "stars": total_stars,
        "contributions": total_contributions,
        "commits": total_commits,
        "top_langs": top_langs,
        "weekly_totals": weekly_totals,
        "synced_date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d UTC"),
    }


def build_svg(m: dict) -> str:
    max_week = max(m["weekly_totals"]) or 1
    bars_svg = []
    bar_x0 = 48
    bar_step = 19.5
    bar_max_h = 62
    base_y = 266

    for idx, val in enumerate(m["weekly_totals"]):
        x = bar_x0 + idx * bar_step
        h = 5 if val == 0 else max(10, round((val / max_week) * bar_max_h))
        y = base_y - h
        if val == 0:
            fill = "#162033"
            opacity = "0.75"
        elif val < max_week * 0.4:
            fill = "#1D4ED8"
            opacity = "0.9"
        elif val < max_week * 0.75:
            fill = "#22D3EE"
            opacity = "0.95"
        else:
            fill = "#34D399"
            opacity = "1"

        delay = (idx * 0.06) % 2.4
        if val > 0:
            bars_svg.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="11" height="{h}" rx="3" fill="{fill}" opacity="{opacity}">'
                f'<animate attributeName="opacity" values="{opacity};0.52;{opacity}" dur="2.6s" begin="{delay:.2f}s" repeatCount="indefinite"/>'
                f"</rect>"
            )
        else:
            bars_svg.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="11" height="{h}" rx="3" fill="{fill}" opacity="{opacity}"/>'
            )

    lang_clips_svg = []
    lang_rows_svg = []
    row_y0 = 92
    row_step = 35
    bar_x = 138
    bar_w_max = 292
    for idx, lang in enumerate(m["top_langs"]):
        y = row_y0 + idx * row_step
        fill_w = max(18.0, (lang["pct"] / 100.0) * bar_w_max)
        color = escape(lang["color"])
        name = escape(lang["name"])
        pct_str = f"{lang['pct']:.1f}%"
        delay = idx * 0.45
        clip_id = f"langClip{idx}"

        lang_clips_svg.append(
            f'<clipPath id="{clip_id}"><rect x="{bar_x}" y="3" width="{fill_w:.1f}" height="8" rx="4"/></clipPath>'
        )

        lang_rows_svg.append(
            f"""
    <g transform="translate(642, {y})">
      <circle cx="6" cy="8" r="4.5" fill="{color}"/>
      <text x="20" y="12" fill="#E2E8F0" class="sans" font-size="13.5" font-weight="600">{name}</text>
      <rect x="{bar_x}" y="3" width="{bar_w_max}" height="8" rx="4" fill="#131D31"/>
      <rect x="{bar_x}" y="3" width="{fill_w:.1f}" height="8" rx="4" fill="{color}" opacity="0.92">
        <animate attributeName="opacity" values="0.82;1;0.82" dur="3.2s" begin="{delay:.2f}s" repeatCount="indefinite"/>
      </rect>
      <g clip-path="url(#{clip_id})">
        <rect x="{bar_x - 36}" y="3" width="36" height="8" fill="#FFFFFF" opacity="0.38">
          <animate attributeName="x" from="{bar_x - 36}" to="{bar_x + fill_w:.1f}" dur="2.8s" begin="{delay:.2f}s" repeatCount="indefinite"/>
        </rect>
      </g>
      <text x="508" y="12" text-anchor="end" fill="#CBD5E1" class="mono" font-size="12" font-weight="600">{pct_str}</text>
    </g>"""
        )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 310" width="1200" height="310" role="img" aria-label="Live GitHub Telemetry for {escape(USERNAME)}">
  <defs>
    <linearGradient id="telBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#070A10"/>
      <stop offset="100%" stop-color="#0C1220"/>
    </linearGradient>
    <pattern id="telGrid" width="24" height="24" patternUnits="userSpaceOnUse">
      <circle cx="12" cy="12" r="0.9" fill="#172033"/>
    </pattern>
    {"".join(lang_clips_svg)}
    <style><![CDATA[
      .mono {{ font-family: 'Cascadia Code', 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace; }}
      .sans {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif; }}
      @keyframes liveBlink {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.35; }}
      }}
      .live-led {{ animation: liveBlink 2s ease-in-out infinite; }}
    ]]></style>
  </defs>

  <rect width="1200" height="310" rx="16" fill="url(#telBg)" stroke="#1E293B" stroke-width="1.5"/>
  <rect width="1200" height="310" rx="16" fill="url(#telGrid)"/>

  <!-- Left Panel: GitHub Telemetry -->
  <rect x="24" y="22" width="564" height="266" rx="12" fill="#0A101D" stroke="#1E293B" stroke-width="1.2"/>
  <circle class="live-led" cx="48" cy="48" r="4" fill="#34D399"/>
  <text x="62" y="52" fill="#94A3B8" class="mono" font-size="11.5" font-weight="700" letter-spacing="1.1">
    GITHUB TELEMETRY // LIVE PULSE
  </text>
  <text x="564" y="52" text-anchor="end" fill="#64748B" class="mono" font-size="10.5">
    @{escape(USERNAME)}
  </text>

  <!-- KPI Cards -->
  <g transform="translate(46, 72)">
    <rect x="0" y="0" width="122" height="74" rx="10" fill="#0F172A" stroke="#1E2D45" stroke-width="1"/>
    <text x="14" y="24" fill="#64748B" class="mono" font-size="10" font-weight="600">PUBLIC REPOS</text>
    <text x="14" y="56" fill="#F8FAFC" class="sans" font-size="28" font-weight="800">{m["public_repos"]}</text>

    <rect x="134" y="0" width="122" height="74" rx="10" fill="#0F172A" stroke="#1E2D45" stroke-width="1"/>
    <text x="148" y="24" fill="#64748B" class="mono" font-size="10" font-weight="600">CONTRIBUTIONS</text>
    <text x="148" y="56" fill="#22D3EE" class="sans" font-size="28" font-weight="800">{m["contributions"]}</text>

    <rect x="268" y="0" width="122" height="74" rx="10" fill="#0F172A" stroke="#1E2D45" stroke-width="1"/>
    <text x="282" y="24" fill="#64748B" class="mono" font-size="10" font-weight="600">COMMITS (12M)</text>
    <text x="282" y="56" fill="#A78BFA" class="sans" font-size="28" font-weight="800">{m["commits"]}</text>

    <rect x="402" y="0" width="122" height="74" rx="10" fill="#0F172A" stroke="#1E2D45" stroke-width="1"/>
    <text x="416" y="24" fill="#64748B" class="mono" font-size="10" font-weight="600">STARS EARNED</text>
    <text x="416" y="56" fill="#34D399" class="sans" font-size="28" font-weight="800">{m["stars"]}</text>
  </g>

  <!-- 26-Week Activity Pulse -->
  <text x="48" y="178" fill="#64748B" class="mono" font-size="10.5" font-weight="600" letter-spacing="0.8">
    26-WEEK CONTRIBUTION CADENCE
  </text>
  <line x1="48" y1="270" x2="556" y2="270" stroke="#1E293B" stroke-width="1"/>
  {"".join(bars_svg)}

  <!-- Right Panel: Language Footprint -->
  <rect x="612" y="22" width="564" height="266" rx="12" fill="#0A101D" stroke="#1E293B" stroke-width="1.2"/>
  <circle cx="636" cy="48" r="4" fill="#3479FF"/>
  <text x="650" y="52" fill="#94A3B8" class="mono" font-size="11.5" font-weight="700" letter-spacing="1.1">
    POLYGLOT STACK // REPO-WEIGHTED
  </text>
  {"".join(lang_rows_svg)}

  <line x1="636" y1="262" x2="1152" y2="262" stroke="#162033" stroke-width="1"/>
  <text x="636" y="278" fill="#64748B" class="mono" font-size="10">
    AUTO-SYNCED VIA GITHUB ACTIONS · {escape(m["synced_date"])}
  </text>
</svg>
"""
    return svg


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("Error: GITHUB_TOKEN environment variable is required.", file=sys.stderr)
        return 1
    user = fetch_github_data(token)
    metrics = compute_metrics(user)
    svg = build_svg(metrics)
    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Wrote {OUTPUT_PATH} ({metrics['public_repos']} public repos, {metrics['contributions']} contributions)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
