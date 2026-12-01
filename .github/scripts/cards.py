#!/usr/bin/env python3
"""Genera tarjetas SVG propias (sin servicios externos) en assets/.

Datos: API REST y GraphQL de GitHub con GITHUB_TOKEN. Solo biblioteca estandar.
Si la red falla, NO se tocan los SVG existentes (se emite ::warning::).

Uso:
  python3 .github/scripts/cards.py            # datos reales (en Actions)
  python3 .github/scripts/cards.py --offline  # placeholders sin red
"""
import datetime as dt
import html
import json
import os
import sys
import textwrap
import urllib.error
import urllib.request

ASSETS = "assets"
P = dict(bg="#1a1110", border="#534341", title="#ffb4a9", text="#e7bdb7",
         muted="#a08c89", accent="#dc0000", accent2="#930009")
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"
LANG_COLORS = {
    "Kotlin": "#A97BFF", "C": "#9aa0a6", "Dart": "#00B4AB", "Python": "#3572A5",
    "Java": "#b07219", "Shell": "#89e051", "C++": "#f34b7d", "Makefile": "#427819",
    "Assembly": "#6E4C13", "HTML": "#e34c26", "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6", "Rust": "#dea584", "Go": "#00ADD8", "CMake": "#DA3434",
    "Batchfile": "#C1F12E", "Roff": "#ecdebe", "Perl": "#0298c3", "AIDL": "#34EB6B",
}
STAR = "M8 .6l2.3 4.9 5.3.7-3.9 3.7 1 5.3L8 12.6 3.3 15.2l1-5.3L.4 6.2l5.3-.7z"


def warn(msg):
    print(f"::warning::{msg}")


def esc(s):
    return html.escape(str(s), quote=True)


def lang_color(name):
    return LANG_COLORS.get(name, "#8b949e")


def num(v):
    return "—" if v is None else f"{v:,}".replace(",", ".")


# ----------------------------------------------------------------- SVG base
def svg(w, h, title, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}">\n'
        f"<title>{esc(title)}</title>\n"
        f'<rect x=".5" y=".5" rx="22" width="{w-1}" height="{h-1}" fill="{P["bg"]}" stroke="{P["border"]}"/>\n'
        f'<g font-family="{FONT}">\n{body}\n</g>\n</svg>\n'
    )


def text(x, y, s, size=14, fill=None, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill or P["text"]}" text-anchor="{anchor}">{esc(s)}</text>')


def heading(title, w=400):
    return (f'<rect x="24" y="26" width="4" height="18" rx="2" fill="{P["accent"]}"/>\n'
            + text(36, 41, title, 17, P["title"], 700))


# --------------------------------------------------------------- tarjetas
def card_stats(owner, d):
    cells = [("Estrellas", d.get("stars")), ("Commits (12 meses)", d.get("commits")),
             ("Pull requests", d.get("prs")), ("Issues", d.get("issues")),
             ("Repos públicos", d.get("repos")), ("Seguidores", d.get("followers"))]
    body = [heading(f"Stats de {owner}")]
    for i, (label, val) in enumerate(cells):
        x = 28 + (i % 2) * 190
        y = 78 + (i // 2) * 46
        body.append(text(x, y, num(val), 22, P["title"], 700))
        body.append(text(x, y + 16, label, 12, P["muted"]))
    return svg(400, 200, f"Stats de GitHub de {owner}", "\n".join(body))


def card_langs(d):
    langs = d.get("langs") or []  # [(name, bytes)]
    body = [heading("Lenguajes más usados")]
    total = sum(b for _, b in langs) or 0
    if not total:
        body.append(text(28, 100, "Sin datos todavía", 14, P["muted"]))
        return svg(400, 200, "Lenguajes más usados", "\n".join(body))
    top = langs[:6]
    shown = sum(b for _, b in top)
    if total > shown:
        top.append(("Otros", total - shown))
    bar_w, x = 344, 28.0
    parts = ['<clipPath id="r"><rect x="28" y="58" width="344" height="10" rx="5"/></clipPath>\n<g clip-path="url(#r)">']
    for name, b in top:
        w = bar_w * b / total
        color = "#534341" if name == "Otros" else lang_color(name)
        parts.append(f'<rect x="{x:.2f}" y="58" width="{w:.2f}" height="10" fill="{color}"/>')
        x += w
    parts.append("</g>")
    body.append("\n".join(parts))
    for i, (name, b) in enumerate(top):
        cx = 28 + (i % 2) * 180
        cy = 96 + (i // 2) * 28
        color = "#534341" if name == "Otros" else lang_color(name)
        body.append(f'<circle cx="{cx+5}" cy="{cy-4}" r="5" fill="{color}"/>')
        body.append(text(cx + 18, cy, f"{name}  {100*b/total:.1f}%", 13))
    return svg(400, 200, "Lenguajes más usados", "\n".join(body))


def card_streak(d):
    cols = [("Contribuciones (12 meses)", num(d.get("total")), d.get("range") or ""),
            ("Racha actual", num(d.get("current")), "días seguidos"),
            ("Racha más larga", num(d.get("longest")), "últimos 12 meses")]
    body = []
    for i, (label, val, sub) in enumerate(cols):
        cx = 137 + i * 273
        body.append(text(cx, 72, val, 38, P["title"], 700, "middle"))
        body.append(text(cx, 98, label, 14, P["text"], 600, "middle"))
        body.append(text(cx, 118, sub, 12, P["muted"], 400, "middle"))
        if i:
            body.append(f'<line x1="{cx-136}" y1="40" x2="{cx-136}" y2="124" stroke="{P["border"]}"/>')
    return svg(820, 160, "Racha de contribuciones", "\n".join(body))


def card_activity(d):
    days = (d.get("days") or [])[-30:]  # [(date, count)]
    w, h = 820, 230
    body = [heading("Actividad · últimos 30 días", w)]
    if len(days) < 2:
        body.append(text(28, 120, "Sin datos todavía", 14, P["muted"]))
        return svg(w, h, "Actividad reciente", "\n".join(body))
    x0, x1, y0, y1 = 48, w - 28, 66, h - 44
    mx = max(c for _, c in days) or 1
    pts = [(x0 + (x1 - x0) * i / (len(days) - 1), y1 - (y1 - y0) * c / mx) for i, (_, c) in enumerate(days)]
    for frac in (0, 0.5, 1):
        gy = y1 - (y1 - y0) * frac
        body.append(f'<line x1="{x0}" y1="{gy:.1f}" x2="{x1}" y2="{gy:.1f}" stroke="{P["border"]}" stroke-dasharray="3 4"/>')
        body.append(text(x0 - 8, gy + 4, f"{mx*frac:.0f}", 11, P["muted"], 400, "end"))
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = f"{x0},{y1} {line} {x1},{y1}"
    body.append(f'<polygon points="{area}" fill="{P["accent"]}" fill-opacity=".22"/>')
    body.append(f'<polyline points="{line}" fill="none" stroke="{P["accent"]}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>')
    for x, y in pts:
        body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" fill="#fff"/>')
    body.append(text(x0, h - 18, days[0][0][5:], 11, P["muted"]))
    body.append(text(x1, h - 18, days[-1][0][5:], 11, P["muted"], 400, "end"))
    return svg(w, h, "Actividad reciente", "\n".join(body))


def card_repo(r):
    name = r.get("name", "repo")
    desc = r.get("description") or "Sin descripción."
    lines = textwrap.wrap(desc, 54)[:2]
    if len(textwrap.wrap(desc, 54)) > 2:
        lines[1] = lines[1][:51].rstrip() + "…"
    body = [f'<path transform="translate(24 24)" d="{STAR}" fill="{P["accent"]}"/>',
            text(48, 38, name, 16, P["title"], 700)]
    for i, ln in enumerate(lines):
        body.append(text(26, 64 + i * 18, ln, 12.5, P["text"]))
    y = 108
    lang = r.get("language")
    x = 26
    if lang:
        body.append(f'<circle cx="{x+5}" cy="{y-4}" r="5" fill="{lang_color(lang)}"/>')
        body.append(text(x + 16, y, lang, 12, P["muted"]))
        x += 28 + 7 * len(lang)
    body.append(f'<path transform="translate({x} {y-12}) scale(.8)" d="{STAR}" fill="{P["muted"]}"/>')
    body.append(text(x + 18, y, num(r.get("stars", 0)), 12, P["muted"]))
    x += 18 + 9 * len(num(r.get("stars", 0))) + 14
    body.append(f'<circle cx="{x+3}" cy="{y-10}" r="2.5" fill="none" stroke="{P["muted"]}"/>'
                f'<circle cx="{x+11}" cy="{y-10}" r="2.5" fill="none" stroke="{P["muted"]}"/>'
                f'<circle cx="{x+7}" cy="{y-2}" r="2.5" fill="none" stroke="{P["muted"]}"/>'
                f'<path d="M{x+3} {y-7.5} v2 q0 2 4 2 q4 0 4 -2 v-2 M{x+7} {y-4.5} v2" fill="none" stroke="{P["muted"]}"/>')
    body.append(text(x + 20, y, num(r.get("forks", 0)), 12, P["muted"]))
    return svg(400, 124, f"Repositorio {name}", "\n".join(body))


# ------------------------------------------------------------------ datos
def _req(url, token, payload=None):
    headers = {"User-Agent": "profile-cards", "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode() if payload else None
    if data:
        headers["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=25) as r:
        return json.load(r)


QUERY = """query($login:String!){user(login:$login){followers{totalCount}
contributionsCollection{totalCommitContributions totalPullRequestContributions
totalIssueContributions contributionCalendar{totalContributions
weeks{contributionDays{date contributionCount}}}}}}"""


def streaks(days):
    today = dt.date.today().isoformat()
    cur = 0
    seq = [(d, c) for d, c in days if d <= today]
    i = len(seq) - 1
    if i >= 0 and seq[i][1] == 0:  # hoy aun sin contribuir: no corta la racha
        i -= 1
    while i >= 0 and seq[i][1] > 0:
        cur += 1
        i -= 1
    best = run = 0
    for _, c in seq:
        run = run + 1 if c > 0 else 0
        best = max(best, run)
    return cur, best


def fetch(owner, token):
    repos = _req(f"https://api.github.com/users/{owner}/repos?per_page=100&type=owner&sort=pushed", token)
    own = [r for r in repos if not r.get("fork") and r["name"].lower() != owner.lower()]
    langs = {}
    for r in own:
        try:
            for k, v in _req(f"https://api.github.com/repos/{owner}/{r['name']}/languages", token).items():
                langs[k] = langs.get(k, 0) + v
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            warn(f"Lenguajes de {r['name']}: {e}")
    gql = _req("https://api.github.com/graphql", token, {"query": QUERY, "variables": {"login": owner}})
    if gql.get("errors") or not gql.get("data", {}).get("user"):
        raise ValueError(f"GraphQL: {gql.get('errors') or 'usuario no encontrado'}")
    u = gql["data"]["user"]
    cc = u["contributionsCollection"]
    days = [(d["date"], d["contributionCount"])
            for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    cur, best = streaks(days)
    return {
        "stats": {"stars": sum(r["stargazers_count"] for r in own), "commits": cc["totalCommitContributions"],
                  "prs": cc["totalPullRequestContributions"], "issues": cc["totalIssueContributions"],
                  "repos": len(own), "followers": u["followers"]["totalCount"]},
        "langs": sorted(langs.items(), key=lambda kv: kv[1], reverse=True),
        "streak": {"total": cc["contributionCalendar"]["totalContributions"], "current": cur,
                   "longest": best, "range": f"{days[0][0]} → {days[-1][0]}"},
        "days": days,
        "repos": [{"name": r["name"], "description": r["description"], "language": r["language"],
                   "stars": r["stargazers_count"], "forks": r["forks_count"], "pushed_at": r["pushed_at"]}
                  for r in own],
    }


def write(name, content):
    os.makedirs(ASSETS, exist_ok=True)
    path = os.path.join(ASSETS, name)
    old = open(path, encoding="utf-8").read() if os.path.exists(path) else None
    if old != content:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"actualizado {path}")


def render_all(owner, data, repos_to_draw):
    write("stats.svg", card_stats(owner, data.get("stats", {})))
    write("languages.svg", card_langs({"langs": data.get("langs")}))
    write("streak.svg", card_streak(data.get("streak", {})))
    write("activity.svg", card_activity({"days": data.get("days")}))
    for r in repos_to_draw:
        write(f"repo-{r['name']}.svg", card_repo(r))


OFFLINE_REPOS = [
    {"name": "aurora-player", "description": "Reproductor de música para Android con Material You.", "language": "Dart", "stars": 0, "forks": 0},
    {"name": "ZeroTK", "description": "Herramientas y utilidades en Kotlin.", "language": "Kotlin", "stars": 0, "forks": 0},
    {"name": "ZERO-002-RTX-Kernel", "description": "Kernel 5.15 para dispositivos Miatoll.", "language": "C", "stars": 0, "forks": 0},
    {"name": "Pixel-Gallery", "description": "Galería de fotos y vídeos para Android con Material You.", "language": "Kotlin", "stars": 3, "forks": 0},
]


def rank_repos(repos, mode, count):
    if mode == "stars":
        ranked = sorted(repos, key=lambda r: (r["stars"], r["pushed_at"] or ""), reverse=True)
    else:
        ranked = sorted(repos, key=lambda r: r["pushed_at"] or "", reverse=True)
    return ranked[:count]


def cleanup_repo_cards(keep):
    if not os.path.isdir(ASSETS):
        return
    wanted = {f"repo-{r['name']}.svg" for r in keep}
    for f in os.listdir(ASSETS):
        if f.startswith("repo-") and f.endswith(".svg") and f not in wanted:
            os.remove(os.path.join(ASSETS, f))
            print(f"eliminado assets/{f}")


def run(owner, token, mode="recent", count=4):
    """Genera todas las tarjetas. Devuelve los repos destacados o None si falla."""
    try:
        data = fetch(owner, token)
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as e:
        warn(f"No se pudieron generar las tarjetas; se conservan las anteriores: {e}")
        return None
    featured = rank_repos(data["repos"], mode, count)
    render_all(owner, {"stats": data["stats"], "langs": data["langs"],
                       "streak": data["streak"], "days": data["days"]}, featured)
    cleanup_repo_cards(featured)
    return featured


def main():
    owner = os.environ.get("OWNER", "JGRyuuTB")
    if "--offline" in sys.argv:
        render_all(owner, {}, OFFLINE_REPOS)
        return 0
    run(owner, os.environ.get("GH_TOKEN", ""), os.environ.get("REPO_MODE", "recent"),
        int(os.environ.get("REPO_COUNT", "4")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
