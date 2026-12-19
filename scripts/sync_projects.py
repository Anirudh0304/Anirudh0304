"""Update the public project cards and both GitSkins map images."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
from itertools import islice
import json
from math import cos, pi, sin, sqrt
import os
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OWNER = "Anirudh0304"
EXCLUDED = {OWNER.lower(), "assignment---xelron", "hr-ai-agent", "my-portfolio-website"}
MODES = ("light", "dark")
RAW = f"https://raw.githubusercontent.com/{OWNER}/{OWNER}/main/"
NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)
COLORS = {"Python": "#3572a5", "Jupyter Notebook": "#da5b0b", "PLpgSQL": "#336790",
          "TypeScript": "#3178c6", "JavaScript": "#b89b00", "HTML": "#e34c26",
          "CSS": "#663399", "Shell": "#89a051"}


def svg(name):
    return f"{{{NS}}}{name}"


def read_url(url, headers=None):
    request = Request(url, headers={"User-Agent": "GitHub-profile-project-sync", **(headers or {})})
    with urlopen(request, timeout=15) as response:
        return response.read()


def public_projects():
    headers = {"Accept": "application/vnd.github+json"}
    if token := os.getenv("GH_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    projects = []
    page = 1
    while True:
        query = urlencode(dict(type="owner", per_page=100, page=page))
        batch = json.loads(read_url(f"https://api.github.com/users/{OWNER}/repos?{query}", headers))
        projects.extend(repo for repo in batch if repo["visibility"] == "public"
                        and repo["name"].lower() not in EXCLUDED)
        if len(batch) < 100:
            break
        page += 1
    return sorted(projects, key=lambda repo: (repo["created_at"], repo["id"]), reverse=True)


def short_name(name):
    return name if len(name) <= 22 else name[:21] + "\u2026"


def map_image(source, projects, mode):
    graph = ET.fromstring(source)
    nodes = graph.findall(f"./{svg('g')}[@class='pop']")
    map_has_full_names = any(node.get("data-repo") for node in nodes)
    stars = {
        (repo["name"] if map_has_full_names else short_name(repo["name"])): f"\u2605 {repo['stargazers_count']}"
        for repo in projects
    }
    existing = {node.get("data-repo", texts[0].text): texts[1].text for node in nodes
                if len(texts := node.findall(svg("text"))) == 2}
    if len(stars) == len(nodes) == len(projects) and existing == stars:
        return source

    # Reuse the GitSkins frame, typography, portrait, and CSS animations.
    title, headline, note, credit = graph.findall(svg("text"))
    font, ink = headline.get("font-family"), headline.get("fill")
    muted = note.get("fill")
    mono = title.get("font-family")
    spoke = "#d0d7de" if mode == "light" else "#262c36"
    for node in list(graph):
        if (node in nodes or node.tag in {svg("line"), svg("path")}
                or node.get("id") == "project-connections" or node.find(svg("animateMotion")) is not None):
            graph.remove(node)

    cx, cy = 440, 290
    positions = []
    for index, repo in enumerate(projects):
        ring, slot = divmod(index, 12)
        angle = -pi / 2 + (slot + (ring % 2) / 2) * pi / 6
        x = round(cx + (210 + ring * 165) * cos(angle), 1)
        y = round(cy + (153 + ring * 112) * sin(angle), 1)
        positions.append((x, y))
    margin_x = max([440, *(abs(x - cx) + 85 for x, _ in positions)])
    margin_y = max([280, *(abs(y - cy) + 112 for _, y in positions)])
    left, top = round(cx - margin_x), round(cy - margin_y - 10)
    width, height = round(2 * margin_x), round(2 * margin_y)
    graph.attrib.update(width=str(width), height=str(height), viewBox=f"{left} {top} {width} {height}")
    graph.set("aria-label", f"A map of {len(projects)} projects by Anirudh")
    for element, y in zip((title, headline, note), (26, 56, 80)):
        element.attrib.update(x=str(left), y=str(top + y))
    credit.attrib.update(x=str(left + width), y=str(top + height - 8))

    # Insert the graph behind the existing portrait and in front of the headings.
    layer = ET.Element(svg("g"), {"id": "project-connections"})
    graph.insert(list(graph).index(note) + 1, layer)

    def add(parent, tag, **attributes):
        return ET.SubElement(parent, svg(tag), {k.replace("_", "-"): str(v) for k, v in attributes.items()})

    for x, y in positions:
        add(layer, "line", x1=cx, y1=cy, x2=x, y2=y, stroke=spoke, **{"class": "draw", "pathLength": 1})
    for index, (repo, (x, y)) in enumerate(zip(projects, positions)):
        language = repo["language"]
        color = COLORS.get(language, "#8b949e")
        connections = (
            position for other, position in zip(projects[:index], positions[:index])
            if (language and other["language"] == language) or set(repo["topics"]).intersection(other["topics"])
        )
        for link, (ox, oy) in enumerate(islice(connections, 3)):
            edge = f"edge-{index}-{link}"
            add(layer, "path", id=edge, d=f"M{x},{y} Q{(x + ox) / 2 + 35},{(y + oy) / 2 - 30} {ox},{oy}",
                fill="none", stroke=color, stroke_opacity=".55", stroke_width="1.6",
                **{"class": "draw", "pathLength": 1})
            particle = add(layer, "circle", r=3, fill=color)
            motion = add(particle, "animateMotion", dur="3.5s", begin="1.5s", repeatCount="indefinite")
            add(motion, "mpath", href=f"#{edge}")
        radius = min(22, 10 + sqrt(repo["stargazers_count"]))
        node = ET.Element(svg("g"), {
            "class": "pop",
            "data-repo": repo["name"],
            "style": f"animation-delay:.2s;transform-origin:{x}px {y}px",
        })
        graph.insert(list(graph).index(layer) + 1, node)
        add(node, "circle", cx=x, cy=y, r=radius + 5, fill=color, opacity=".16")
        add(node, "circle", cx=x, cy=y, r=radius, fill=color)
        add(node, "text", x=x, y=y + radius + 17, font_family=font, font_size="12.5",
            font_weight=600, fill=ink, text_anchor="middle").text = short_name(repo["name"])
        add(node, "text", x=x, y=y + radius + 31, font_family=mono, font_size="10.5",
            fill=muted, text_anchor="middle").text = f"\u2605 {repo['stargazers_count']}"
    return ET.tostring(graph, encoding="utf-8") + b"\n"


def stamped_url(path, data):
    return f"{RAW}{path.as_posix()}?v={sha256(data).hexdigest()[:12]}"


def fallback_card(repo):
    """Keep the same card footprint if GitSkins hasn't indexed a project yet."""
    name = escape(repo["name"])
    label = escape(repo["language"] or "Repository")
    display = escape(short_name(repo["name"]))
    color = COLORS.get(repo["language"], "#8b949e")
    stars = repo["stargazers_count"]
    return f"""<svg xmlns="{NS}" viewBox="0 0 430 300" role="img" aria-label="{name}">
<style>
:root{{--panel:#151b23;--border:#262c36;--ink:#f0f6fc;--muted:#9198a1}}
@media(prefers-color-scheme:light){{:root{{--panel:#f6f8fa;--border:#d0d7de;--ink:#1f2328;--muted:#59636e}}}}
text{{font-family:system-ui,sans-serif;fill:var(--ink)}} .meta{{fill:var(--muted)}}
</style>
<rect x=".5" y=".5" width="429" height="299" rx="12" fill="var(--panel)" stroke="var(--border)"/>
<circle cx="215" cy="112" r="57" fill="{color}" opacity=".14"/>
<circle cx="215" cy="112" r="39" fill="none" stroke="{color}" stroke-width="2"/>
<text x="215" y="119" text-anchor="middle" font-size="16" font-weight="700">{label}</text>
<path d="M0 230H430" stroke="var(--border)"/>
<rect x="10" y="255" width="21" height="21" rx="4.6" fill="{color}"/>
<text x="36" y="271" font-size="16" font-weight="700">{display}</text>
<text x="410" y="271" font-size="13" text-anchor="end" class="meta">&#9733; {stars}</text>
</svg>
""".encode("utf-8")


def card(repo):
    name = repo["name"]
    base = "https://www.gitskins.com/api/section/map-card?"
    urls = [base + urlencode(dict(username=OWNER, i=0, r=name, mode=mode, v="profile-sync")) for mode in MODES]
    try:
        for url in urls:
            artwork = ET.fromstring(read_url(url))
            if not artwork.get("aria-label", "").startswith(f"{name}:"):
                raise ValueError("GitSkins has not indexed this project")
    except (URLError, OSError, ET.ParseError, ValueError):
        path = Path("assets/project-card-fallbacks") / f"{name}.svg"
        data = fallback_card(repo)
        url = stamped_url(path, data)
        urls = [url, url]
        fallback = (path, data)
    else:
        fallback = None
    image = picture(*urls, width="49%", alt=name)
    return f'<a href="https://github.com/{OWNER}/{escape(name, quote=True)}">{image}</a>', fallback


def picture(light, dark, *, width, alt):
    return (f'<picture><source media="(prefers-color-scheme: light)" srcset="{escape(light, quote=True)}" />'
            f'<img src="{escape(dark, quote=True)}" width="{width}" alt="{escape(alt, quote=True)}" /></picture>')


def section(readme, key, contents):
    start, end = f"<!-- {key}:start -->", f"<!-- {key}:end -->"
    before, separator, body = readme.partition(start)
    _, stop, after = body.partition(end)
    if not separator or not stop:
        raise ValueError(f"Missing {key} markers")
    return f"{before}{start}\n{contents}\n{end}{after}"


def sync(projects):
    outputs = {}
    maps = []
    for mode in MODES:
        path = Path(f"assets/project-map-{mode}.svg")
        data = map_image((ROOT / path).read_bytes(), projects, mode)
        outputs[path] = data
        maps.append(stamped_url(path, data))
    with ThreadPoolExecutor(max_workers=6) as workers:
        results = list(workers.map(card, projects))
    cards = []
    for markup, fallback in results:
        cards.append(markup)
        if fallback:
            path, data = fallback
            outputs[path] = data
    rows = [" ".join(cards[i:i + 2]) for i in range(0, len(cards), 2)]
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    readme_path = Path("README.md")
    readme = (ROOT / readme_path).read_text(encoding="utf-8")
    readme = section(readme, "project-map", picture(*maps, width="100%", alt="GitSkins map of my public projects"))
    readme = section(readme, "project-cards", "\n".join([f"<!-- Projects checked {month} -->", *(rows or ["No public projects yet."])]))
    outputs[readme_path] = readme.encode("utf-8")
    for path, data in outputs.items():
        target = ROOT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    for stale in (ROOT / "assets/project-card-fallbacks").glob("*.svg"):
        if stale.relative_to(ROOT) not in outputs:
            stale.unlink()
    print(f"Synced {len(projects)} public projects ({sum(bool(fallback) for _, fallback in results)} fallback cards).")


if __name__ == "__main__":
    sync(public_projects())
