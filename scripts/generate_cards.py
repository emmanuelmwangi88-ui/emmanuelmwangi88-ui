#!/usr/bin/env python3
"""Generate self-hosted GitHub stats and top-languages cards (light + dark SVGs).

Runs inside GitHub Actions with the built-in GITHUB_TOKEN, so it does not depend
on any third-party card service. Standard library only.

Env:
  GITHUB_TOKEN   token provided by Actions
  GH_USER        GitHub username (defaults to the repository owner)
  EXCLUDE_REPOS  optional comma-separated repo names to ignore in the language card
  OUT_DIR        output folder (default: dist)
  MOCK           set to 1 to render sample data without calling the API
"""
import json
import os
import urllib.request
from html import escape

USER = os.environ.get("GH_USER") or os.environ.get("GITHUB_REPOSITORY_OWNER", "emmanuelmwangi88-ui")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = os.environ.get("OUT_DIR", "dist")
EXCLUDE = {x.strip().lower() for x in os.environ.get("EXCLUDE_REPOS", "").split(",") if x.strip()}

THEMES = {
    "light": dict(bg="#FFFFFF", border="#D0D7DE", title="#6D28D9", text="#1F2328", muted="#57606A", track="#EAEEF2"),
    "dark": dict(bg="#0D1117", border="#30363D", title="#A78BFA", text="#E6EDF3", muted="#9DA7B3", track="#21262D"),
}

LANG_COLORS = {
    "Kotlin": "#A97BFF", "Python": "#3572A5", "JavaScript": "#F1E05A", "TypeScript": "#3178C6",
    "HTML": "#E34C26", "CSS": "#663399", "Java": "#B07219", "Shell": "#89E051", "PLpgSQL": "#336790",
    "SQL": "#E38C00", "Jupyter Notebook": "#DA5B0B", "Dart": "#00B4AB", "C++": "#F34B7D", "C": "#555555",
}
FALLBACK = ["#6D28D9", "#0E7490", "#DB2777", "#65A30D", "#D97706", "#475569"]


def api(path):
    req = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "profile-cards",
                 **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {})},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def collect():
    if os.environ.get("MOCK") == "1":
        langs = {"Kotlin": 612000, "JavaScript": 301000, "HTML": 188000, "TypeScript": 96000,
                 "Python": 64000, "CSS": 52000, "PLpgSQL": 31000}
        return dict(repos=41, stars=12, forks=3, followers=9, langs=langs)
    user = api(f"/users/{USER}")
    repos, page = [], 1
    while True:
        chunk = api(f"/users/{USER}/repos?per_page=100&type=owner&page={page}")
        repos += chunk
        if len(chunk) < 100:
            break
        page += 1
    own = [r for r in repos if not r.get("fork")]
    langs = {}
    for r in own:
        if r["name"].lower() in EXCLUDE:
            continue
        try:
            for k, v in api(f"/repos/{USER}/{r['name']}/languages").items():
                langs[k] = langs.get(k, 0) + v
        except Exception as exc:  # keep going if one repo fails
            print("skip", r["name"], exc)
    return dict(
        repos=user.get("public_repos", len(own)),
        stars=sum(r.get("stargazers_count", 0) for r in own),
        forks=sum(r.get("forks_count", 0) for r in own),
        followers=user.get("followers", 0),
        langs=langs,
    )


def frame(t, title, body, h):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="420" height="{h}" viewBox="0 0 420 {h}" role="img" aria-label="{escape(title)}">'
        f'<rect x="0.5" y="0.5" width="419" height="{h-1}" rx="10" fill="{t["bg"]}" stroke="{t["border"]}"/>'
        f'<text x="24" y="38" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" font-size="18" font-weight="700" fill="{t["title"]}">{escape(title)}</text>'
        f"{body}</svg>"
    )


def stats_svg(t, d):
    rows = [("Public repositories", d["repos"]), ("Total stars earned", d["stars"]),
            ("Total forks", d["forks"]), ("Followers", d["followers"]), ("Languages used", len(d["langs"]))]
    out = []
    for i, (label, val) in enumerate(rows):
        y = 72 + i * 28
        out.append(
            f'<text x="24" y="{y}" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" font-size="14" fill="{t["muted"]}">{escape(label)}</text>'
            f'<text x="396" y="{y}" text-anchor="end" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" font-size="15" font-weight="700" fill="{t["text"]}">{val}</text>'
        )
    return frame(t, "GitHub stats", "".join(out), 200)


def langs_svg(t, d):
    total = sum(d["langs"].values()) or 1
    top = sorted(d["langs"].items(), key=lambda kv: -kv[1])[:6]
    colors = [LANG_COLORS.get(n, FALLBACK[i % len(FALLBACK)]) for i, (n, _) in enumerate(top)]
    shown = sum(v for _, v in top)
    bar, x = [], 24.0
    for (n, v), c in zip(top, colors):
        w = 372.0 * v / shown
        bar.append(f'<rect x="{x:.1f}" y="54" width="{w:.1f}" height="10" fill="{c}"/>')
        x += w
    legend = []
    for i, ((n, v), c) in enumerate(zip(top, colors)):
        col, row = i % 2, i // 2
        lx, ly = 24 + col * 190, 96 + row * 28
        pct = 100.0 * v / total
        legend.append(
            f'<circle cx="{lx+5}" cy="{ly-5}" r="5" fill="{c}"/>'
            f'<text x="{lx+18}" y="{ly}" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" font-size="13" fill="{t["text"]}">{escape(n)} <tspan fill="{t["muted"]}">{pct:.1f}%</tspan></text>'
        )
    body = (f'<clipPath id="r"><rect x="24" y="54" width="372" height="10" rx="5"/></clipPath>'
            f'<rect x="24" y="54" width="372" height="10" rx="5" fill="{t["track"]}"/>'
            f'<g clip-path="url(#r)">{"".join(bar)}</g>{"".join(legend)}')
    return frame(t, "Top languages", body, 200)


def main():
    os.makedirs(OUT, exist_ok=True)
    data = collect()
    for name, t in THEMES.items():
        with open(os.path.join(OUT, f"stats-{name}.svg"), "w", encoding="utf-8") as f:
            f.write(stats_svg(t, data))
        with open(os.path.join(OUT, f"languages-{name}.svg"), "w", encoding="utf-8") as f:
            f.write(langs_svg(t, data))
    print("wrote cards to", OUT)


if __name__ == "__main__":
    main()
