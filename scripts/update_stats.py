#!/usr/bin/env python3
"""Fetch Hackatime stats and render light/dark SVGs matching ketrax.ovh."""

from __future__ import annotations

import html
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
HACKATIME_USER = os.environ.get("HACKATIME_USER", "2061")

EXCLUDED = {
    "other",
    "unknown",
    "plain text",
    "text",
    "env file",
    "gitignore file",
    "godot resource",
    "markdown",
    "yaml",
    "json",
    "json with comments",
    "xml",
    "toml",
    "ini",
    "csv",
    "properties",
    "editorconfig",
    "docker",
    "dockerfile",
    "makefile",
    "cmake",
    "batch",
    "groovy",
    "log",
}

ALIASES = {
    "gdscript3": "GDScript",
    "gdscript 3": "GDScript",
    "gdscript": "GDScript",
    "typescript": "TypeScript",
    "typescript jsx": "TypeScript",
    "typescript react": "TypeScript",
    "typescriptreact": "TypeScript",
    "tsx": "TypeScript",
    "javascript": "JavaScript",
    "javascript jsx": "JavaScript",
    "javascript react": "JavaScript",
    "javascriptreact": "JavaScript",
    "jsx": "JavaScript",
    "c#": "C#",
    "csharp": "C#",
    "c sharp": "C#",
}

THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#F7F5F0",
        "surface": "#EAE5DB",
        "ink": "#161513",
        "ink_secondary": "#4E4A43",
        "ink_muted": "#6C675E",
        "border": "#E2DDD3",
        "palette": ["#B8431B", "#2B6E6B", "#4E6B8A", "#9E7735", "#607A54", "#7D5678"],
    },
    "dark": {
        "bg": "#121110",
        "surface": "#22201D",
        "ink": "#F2EDE4",
        "ink_secondary": "#BCB4A7",
        "ink_muted": "#968E81",
        "border": "#2B2825",
        "palette": ["#E5A93C", "#4FB3AD", "#7CA0D1", "#D97B55", "#8CB374", "#B58DB8"],
    },
}


def normalize_key(name: str) -> str:
    return re.sub(r"[\s_.-]+", " ", name.strip().lower()).strip()


def format_duration(seconds: int) -> str:
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    return f"{hours}h {minutes:02d}m" if hours > 0 else f"{minutes}m"


def fetch_hackatime(retries: int = 3) -> dict[str, Any]:
    url = f"https://hackatime.hackclub.com/api/v1/users/{HACKATIME_USER}/stats"
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "ketr4x-profile-stats/1.0"}
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            data = raw.get("data") or {}
            total_seconds = int(data.get("total_seconds") or 0)
            if total_seconds <= 0:
                raise RuntimeError("Hackatime returned empty total_seconds")

            merged_secs: dict[str, int] = {}
            display_names: dict[str, str] = {}
            for item in data.get("languages", []):
                raw_name = str(item.get("name", "")).strip()
                key = normalize_key(raw_name)
                if not key or key in EXCLUDED:
                    continue
                secs = int(item.get("total_seconds") or 0)
                if secs <= 0:
                    continue
                label = ALIASES.get(key)
                bucket = normalize_key(label) if label else key
                display_names.setdefault(bucket, label or raw_name)
                merged_secs[bucket] = merged_secs.get(bucket, 0) + secs

            top = sorted(merged_secs.items(), key=lambda kv: kv[1], reverse=True)[:6]
            segments = [
                {"name": display_names[bucket], "seconds": secs}
                for bucket, secs in top
            ]

            return {
                "total_seconds": total_seconds,
                "total_text": format_duration(total_seconds),
                "range_label": str(data.get("human_readable_range") or "All Time").lower(),
                "segments": segments,
            }
        except (
            urllib.error.URLError,
            http.client.HTTPException,
            OSError,
            TimeoutError,
            RuntimeError,
            json.JSONDecodeError,
        ) as exc:
            last_err = exc
            if attempt + 1 < retries:
                time.sleep(2 * (attempt + 1))

    raise RuntimeError(f"Failed to fetch Hackatime stats: {last_err}")


def render_svg(theme_name: str, stats: dict[str, Any]) -> str:
    t = THEMES[theme_name]
    serif = "'Georgia', 'Liberation Serif', 'Noto Serif', 'DejaVu Serif', 'Times New Roman', serif"
    sans = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', 'Liberation Sans', 'DejaVu Sans', Arial, sans-serif"
    mono = "ui-monospace, 'SFMono-Regular', 'Cascadia Mono', 'JetBrains Mono', 'Liberation Mono', 'DejaVu Sans Mono', 'Menlo', 'Consolas', monospace"

    segments = stats["segments"]
    denom = sum(s["seconds"] for s in segments) or 1

    bar_x = 34.0
    bar_y = 68.0
    bar_w = 772.0
    bar_h = 10.0
    gap = 2.0
    usable_w = bar_w - gap * max(0, len(segments) - 1)

    bar_rects = []
    cursor = bar_x
    for idx, seg in enumerate(segments):
        color = t["palette"][idx % len(t["palette"])]
        w = usable_w * (seg["seconds"] / denom)
        bar_rects.append(
            f'    <rect x="{cursor:.2f}" y="{bar_y:.1f}" width="{w:.2f}" height="{bar_h:.1f}" fill="{color}"/>'
        )
        cursor += w + gap

    # Three equal 226px columns with 47px gutters
    col_bounds = [(34, 260), (307, 533), (580, 806)]
    legend_rows = []
    for idx, seg in enumerate(segments[:6]):
        col = idx % 3
        row = idx // 3
        x0, x1 = col_bounds[col]
        y = 113 + row * 31
        color = t["palette"][idx % len(t["palette"])]
        name_esc = html.escape(seg["name"])
        dur_esc = html.escape(format_duration(seg["seconds"]))
        legend_rows.append(
            f'  <circle cx="{x0 + 4.5}" cy="{y - 5}" r="4.2" fill="{color}"/>\n'
            f'  <text x="{x0 + 18}" y="{y}" class="sans" font-size="14.5" font-weight="500" fill="{t["ink"]}">{name_esc}</text>\n'
            f'  <text x="{x1}" y="{y}" text-anchor="end" class="mono" font-size="13.5" fill="{t["ink_secondary"]}">{dur_esc}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="840" height="170" viewBox="0 0 840 170" role="img" aria-label="Hackatime coding stats for ketr4x">
  <title>Hackatime coding stats — ketr4x</title>
  <style>
    .serif {{ font-family: {serif}; }}
    .sans {{ font-family: {sans}; }}
    .mono {{ font-family: {mono}; }}
  </style>

  <defs>
    <clipPath id="bar-clip-{theme_name}">
      <rect x="{bar_x:.0f}" y="{bar_y:.0f}" width="{bar_w:.0f}" height="{bar_h:.0f}" rx="5"/>
    </clipPath>
  </defs>

  <rect x="0.5" y="0.5" width="839" height="169" rx="10" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1"/>

  <text x="34" y="48">
    <tspan class="serif" font-size="28" font-weight="400" letter-spacing="-0.4" fill="{t['ink']}">{html.escape(stats['total_text'])}</tspan>
    <tspan dx="10" class="sans" font-size="14.5" fill="{t['ink_muted']}">on Hackatime</tspan>
  </text>
  <text x="806" y="48" text-anchor="end" class="mono" font-size="12.5" fill="{t['ink_muted']}">top 6 · {html.escape(stats['range_label'])}</text>

  <rect x="{bar_x:.0f}" y="{bar_y:.0f}" width="{bar_w:.0f}" height="{bar_h:.0f}" rx="5" fill="{t['surface']}"/>
  <g clip-path="url(#bar-clip-{theme_name})">
{chr(10).join(bar_rects)}
  </g>

{chr(10).join(legend_rows)}
</svg>
"""


def main() -> int:
    stats = fetch_hackatime()
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for theme_name in ("light", "dark"):
        (ASSETS_DIR / f"stats-{theme_name}.svg").write_text(
            render_svg(theme_name, stats), encoding="utf-8"
        )
    summary = ", ".join(f"{s['name']} {format_duration(s['seconds'])}" for s in stats["segments"])
    print(f"Updated stats SVGs: {stats['total_text']} ({summary})")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"[error] {exc}", file=sys.stderr)
        raise SystemExit(1)
