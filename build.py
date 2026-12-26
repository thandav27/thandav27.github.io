#!/usr/bin/env python3
"""
The Compound Journal — a tiny static blog builder.

Turns Markdown files in posts/ and pages/ into a complete website in _site/.

Usage:
    python build.py                 Build the site into _site/
    python build.py --drafts        Build, including posts marked `draft: true`
    python build.py serve           Build and preview at http://localhost:8000 (includes letters)
    python build.py new "My title"  Create a new post file for today

Or write in the browser: open /write/ on your site (The Writing Desk).
"""

import html
import json
import math
import re
import shutil
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from email.utils import format_datetime
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent
POSTS_DIR = ROOT / "posts"
PAGES_DIR = ROOT / "pages"
STATIC_DIR = ROOT / "static"
OUT = ROOT / "_site"

CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def url(path=""):
    """Site-relative URL that respects base_path (needed for project sites)."""
    base = CONFIG["base_path"].rstrip("/")
    return f"{base}/{path.lstrip('/')}"


def absolute_url(path=""):
    return CONFIG["site_url"].rstrip("/") + url(path)


def slugify(text):
    import unicodedata
    text = text.lower().strip()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^\w\s-]", "", text)
    return re.sub(r"[\s_-]+", "-", text).strip("-")


def esc(text):
    return html.escape(str(text), quote=True)


def roman(n):
    vals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
            (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    out = ""
    for v, s in vals:
        while n >= v:
            out += s
            n -= v
    return out


def nice_date(d):
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def parse_front_matter(text, source):
    """Read the simple `key: value` block between the two --- lines."""
    if not text.startswith("---"):
        raise ValueError(f"{source.name}: file must start with a --- front-matter block")
    _, front, body = text.split("---", 2)
    meta = {}
    for line in front.strip().splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            value = [v.strip().strip("\"'") for v in value[1:-1].split(",") if v.strip()]
        else:
            value = value.strip("\"'")
        meta[key.strip().lower()] = value
    return meta, body.lstrip("\n")


def render_markdown(text):
    return markdown.markdown(
        text, extensions=["extra", "smarty", "sane_lists"], output_format="html5"
    )


def first_paragraph(html_text):
    m = re.search(r"<p>.*?</p>", html_text, re.S)
    return m.group(0) if m else ""


def reading_time(text):
    words = len(re.findall(r"\w+", text))
    return max(1, math.ceil(words / CONFIG.get("words_per_minute", 200)))


def write(path, content):
    target = OUT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


# --------------------------------------------------------------------------
# Loading content
# --------------------------------------------------------------------------

def load_posts(include_drafts=False):
    posts = []
    for file in sorted(POSTS_DIR.glob("*.md")):
        meta, body = parse_front_matter(file.read_text(encoding="utf-8"), file)
        if str(meta.get("draft", "false")).lower() == "true" and not include_drafts:
            continue

        # Date: from front matter, or from a YYYY-MM-DD- filename prefix.
        raw_date = meta.get("date")
        name_match = re.match(r"(\d{4}-\d{2}-\d{2})-(.+)", file.stem)
        if not raw_date and name_match:
            raw_date = name_match.group(1)
        if not raw_date:
            raise ValueError(f"{file.name}: add a `date: YYYY-MM-DD` line")
        post_date = datetime.strptime(raw_date, "%Y-%m-%d").date()

        slug = meta.get("slug") or (name_match.group(2) if name_match else file.stem)
        tags = meta.get("tags", [])
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",") if t.strip()]

        posts.append({
            "title": meta.get("title", slug.replace("-", " ").title()),
            "date": post_date,
            "tags": [t.lower() for t in tags],
            "description": meta.get("description", ""),
            "slug": slugify(slug),
            "html": render_markdown(body),
            "excerpt": first_paragraph(render_markdown(body)),
            "minutes": reading_time(body),
            "draft": str(meta.get("draft", "false")).lower() == "true",
        })

    posts.sort(key=lambda p: (p["date"], p["title"]), reverse=True)
    for i, p in enumerate(posts):
        p["url"] = url(f"posts/{p['slug']}/")
        p["number"] = roman(len(posts) - i)   # oldest entry is I
    slugs = [p["slug"] for p in posts]
    dupes = {s for s in slugs if slugs.count(s) > 1}
    if dupes:
        raise ValueError(f"Two posts share the same slug: {', '.join(dupes)}")
    return posts


def load_pages():
    pages = []
    if PAGES_DIR.exists():
        for file in sorted(PAGES_DIR.glob("*.md")):
            meta, body = parse_front_matter(file.read_text(encoding="utf-8"), file)
            pages.append({
                "title": meta.get("title", file.stem.title()),
                "description": meta.get("description", ""),
                "slug": slugify(meta.get("slug", file.stem)),
                "html": render_markdown(body),
            })
    return pages


# --------------------------------------------------------------------------
# Templates
# --------------------------------------------------------------------------

THEME_SCRIPT = """<script>
(function () {
  var stored = null;
  try { stored = localStorage.getItem('theme'); } catch (e) {}
  document.documentElement.setAttribute('data-theme', stored === 'dark' ? 'dark' : 'light');
})();
</script>"""

TOGGLE_SCRIPT = """<script>
document.querySelector('.theme-toggle').addEventListener('click', function () {
  var root = document.documentElement;
  var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
  root.setAttribute('data-theme', next);
  try { localStorage.setItem('theme', next); } catch (e) {}
});
</script>"""


def layout(content, title=None, description=None, path="", active="", home=False):
    page_title = f"{title} · {CONFIG['title']}" if title else CONFIG["title"]
    desc = description or CONFIG["description"]

    def nav_link(href, label, key):
        current = ' aria-current="page"' if active == key else ""
        return f'<a href="{url(href)}"{current}>{label}</a>'

    return f"""<!DOCTYPE html>
<html lang="{CONFIG.get('language', 'en')}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(page_title)}</title>
<meta name="description" content="{esc(desc)}">
<meta property="og:title" content="{esc(title or CONFIG['title'])}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(absolute_url(path))}">
<meta property="og:site_name" content="{esc(CONFIG['title'])}">
<link rel="canonical" href="{esc(absolute_url(path))}">
<link rel="alternate" type="application/rss+xml" title="{esc(CONFIG['title'])}" href="{url('feed.xml')}">
<link rel="icon" href="{url('static/favicon.svg')}" type="image/svg+xml">
<link rel="stylesheet" href="{url('static/style.css')}">
{THEME_SCRIPT}
</head>
<body>
<a class="skip-link" href="#main">Skip to content</a>
<header class="site-header">
  {'' if home else f'<a class="site-title" href="{url()}">{esc(CONFIG["title"])}</a>'}
  <nav>
    {nav_link('archive/', 'Entries', 'archive')}<span class="sep">·</span>
    {nav_link('tags/', 'Themes', 'tags')}<span class="sep">·</span>
    {nav_link('about/', 'About', 'about')}
    <button class="theme-toggle" type="button" aria-label="Toggle dark mode">
      <span class="icon-sun" aria-hidden="true">☀</span><span class="icon-moon" aria-hidden="true">☾</span>
    </button>
  </nav>
</header>
<main id="main">
{content}
</main>
<footer class="site-footer">
  <div class="fleuron" aria-hidden="true">❦</div>
  <p>© {date.today().year} {esc(CONFIG['author'])} · <a href="{url('feed.xml')}">RSS</a></p>
</footer>
{TOGGLE_SCRIPT}
</body>
</html>
"""


def post_meta_line(post):
    return (f'<time datetime="{post["date"].isoformat()}">{nice_date(post["date"])}</time>'
            f'<span class="dot">·</span>{post["minutes"]} min read')


def tag_links(tags):
    return " ".join(f'<a class="tag" href="{url(f"tags/{slugify(t)}/")}">{esc(t)}</a>' for t in tags)


def post_list(posts, show_description=True):
    items = []
    for p in posts:
        desc = f'<p class="post-desc">{esc(p["description"])}</p>' if show_description and p["description"] else ""
        draft = ' <span class="draft-badge">draft</span>' if p["draft"] else ""
        items.append(f"""<li class="post-item">
  <div class="numeral">{p['number']}</div>
  <a class="post-link entry-link" href="{p['url']}">{esc(p['title'])}</a>{draft}
  {desc}
  <div class="post-meta">{post_meta_line(p)}</div>
</li>""")
    return f'<ul class="post-list">{"".join(items)}</ul>'


# --------------------------------------------------------------------------
# Page builders
# --------------------------------------------------------------------------

def build_home(posts):
    words = CONFIG["title"].split()
    if len(words) == 3:   # "The Compound Journal" -> The *Compound* / Journal
        title_html = f"{esc(words[0])} <em>{esc(words[1])}</em><br>{esc(words[2])}"
    else:
        title_html = esc(CONFIG["title"])

    if posts:
        latest = posts[0]
        # The one-line description is the hook; fall back to the opening paragraph if there is none.
        if latest["description"]:
            lead = f'<p class="featured-lead">{esc(latest["description"])}</p>'
        else:
            lead = f'<div class="prose featured-excerpt">{latest["excerpt"]}</div>'
        featured = f"""<section class="featured">
  <p class="section-label">The latest entry</p>
  <div class="numeral">{latest['number']}</div>
  <h2 class="featured-title"><a class="entry-link" href="{latest['url']}">{esc(latest['title'])}</a></h2>
  <div class="post-meta">{post_meta_line(latest)}</div>
  {lead}
  <a class="continue" href="{latest['url']}">Read the full entry <span aria-hidden="true">→</span></a>
</section>"""
    else:
        featured = "<p>No entries yet. The first one is coming.</p>"

    earlier = posts[1: CONFIG.get("posts_on_home", 8)]
    earlier_html = ""
    if earlier:
        earlier_html = f"""<section class="home-list">
  <div class="dots" aria-hidden="true">· · ·</div>
  <p class="section-label">Earlier entries</p>
  {post_list(earlier)}
</section>"""
    more = ""
    hidden = len(posts) - (1 + len(earlier))
    if hidden > 0:
        words = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
        count = words[hidden] if hidden < len(words) else str(hidden)
        noun = "entry" if hidden == 1 else "entries"
        more = f"""<section class="more-entries">
  <div class="fleuron" aria-hidden="true">❦</div>
  <p class="more-note">{count.capitalize()} more {noun} in the journal.</p>
  <a class="more-link" href="{url("archive/")}">See all {len(posts)} entries <span aria-hidden="true">→</span></a>
</section>"""

    content = f"""<section class="masthead">
  <div class="fleuron" aria-hidden="true">❦</div>
  <h1>{title_html}</h1>
  <p class="tagline">{esc(CONFIG['tagline'])}</p>
  <div class="dots" aria-hidden="true">· · ·</div>
</section>
{featured}
{earlier_html}
{more}"""
    write("index.html", layout(content, path="", home=True))


def build_post(post, newer, older, related):
    nav = ""
    if newer or older:
        prev_html = (f'<a class="older" href="{older["url"]}"><span>← Older</span>{esc(older["title"])}</a>'
                     if older else "<span></span>")
        next_html = (f'<a class="newer" href="{newer["url"]}"><span>Newer →</span>{esc(newer["title"])}</a>'
                     if newer else "<span></span>")
        nav = f'<nav class="post-nav" aria-label="More entries">{prev_html}{next_html}</nav>'

    related_html = ""
    if related:
        related_html = f"""<aside class="related">
  <h2 class="section-label">You might also like</h2>
  {post_list(related, show_description=False)}
</aside>"""

    tags_html = f'<div class="post-tags">{tag_links(post["tags"])}</div>' if post["tags"] else ""
    content = f"""<article class="post">
  <header class="post-header">
    <p class="eyebrow">Entry {post['number']}{(' · Of ' + esc(post['tags'][0].title())) if post['tags'] else ''}</p>
    <h1>{esc(post['title'])}</h1>
    <div class="post-meta">{post_meta_line(post)}</div>
  </header>
  <div class="prose">
{post['html']}
  </div>
  {tags_html}
</article>
{nav}
{related_html}"""
    write(f"posts/{post['slug']}/index.html",
          layout(content, post["title"], post["description"], f"posts/{post['slug']}/"))


def build_archive(posts):
    by_year = defaultdict(list)
    for p in posts:
        by_year[p["date"].year].append(p)
    sections = []
    for year in sorted(by_year, reverse=True):
        rows = "".join(
            f'<li><time datetime="{p["date"].isoformat()}">{p["date"].day} {MONTHS[p["date"].month - 1][:3]}</time>'
            f'<a href="{p["url"]}">{esc(p["title"])}</a></li>'
            for p in by_year[year]
        )
        sections.append(f'<section class="year"><h2>{year}</h2><ul class="archive-list">{rows}</ul></section>')
    count = f"{len(posts)} entr{'y' if len(posts) == 1 else 'ies'}, newest first."
    content = f"""<header class="page-header"><h1>Entries</h1><p class="lede">{count}</p></header>
{''.join(sections)}"""
    write("archive/index.html", layout(content, "Entries", path="archive/", active="archive"))


def build_tags(posts):
    tags = defaultdict(list)
    for p in posts:
        for t in p["tags"]:
            tags[t].append(p)
    cloud = "".join(
        f'<li><a href="{url(f"tags/{slugify(t)}/")}">{esc(t)}</a><span class="count">{len(ps)}</span></li>'
        for t, ps in sorted(tags.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    )
    content = f"""<header class="page-header"><h1>Themes</h1>
<p class="lede">The threads that keep coming back.</p></header>
<ul class="tag-index">{cloud}</ul>"""
    write("tags/index.html", layout(content, "Themes", path="tags/", active="tags"))

    for t, ps in tags.items():
        content = f"""<header class="page-header"><p class="eyebrow">Theme</p><h1>{esc(t)}</h1>
<p class="lede">{len(ps)} entr{'y' if len(ps) == 1 else 'ies'} on this thread.</p></header>
{post_list(ps)}"""
        write(f"tags/{slugify(t)}/index.html",
              layout(content, t.title(), path=f"tags/{slugify(t)}/", active="tags"))


def build_pages(pages):
    for page in pages:
        content = f"""<article class="post">
  <header class="post-header"><h1>{esc(page['title'])}</h1></header>
  <div class="prose">{page['html']}</div>
</article>"""
        write(f"{page['slug']}/index.html",
              layout(content, page["title"], page["description"], f"{page['slug']}/", active=page["slug"]))


def build_404():
    content = f"""<header class="page-header"><h1>Lost the thread</h1>
<p class="lede">This page doesn't exist, or it moved. Try the <a href="{url('archive/')}">archive</a>.</p></header>"""
    write("404.html", layout(content, "Not found"))


def build_feed(posts):
    items = []
    for p in posts[:20]:
        pub = format_datetime(datetime(p["date"].year, p["date"].month, p["date"].day, tzinfo=timezone.utc))
        link = absolute_url(f"posts/{p['slug']}/")
        items.append(f"""<item>
  <title>{esc(p['title'])}</title>
  <link>{link}</link>
  <guid>{link}</guid>
  <pubDate>{pub}</pubDate>
  <description>{esc(p['html'])}</description>
</item>""")
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
<channel>
  <title>{esc(CONFIG['title'])}</title>
  <link>{absolute_url()}</link>
  <description>{esc(CONFIG['description'])}</description>
  <language>{CONFIG.get('language', 'en')}</language>
  {''.join(items)}
</channel>
</rss>
"""
    write("feed.xml", feed)


def build_sitemap(posts, pages):
    paths = ["", "archive/", "tags/"] + [f"posts/{p['slug']}/" for p in posts] + [f"{pg['slug']}/" for pg in pages]
    tags = {slugify(t) for p in posts for t in p["tags"]}
    paths += [f"tags/{t}/" for t in sorted(tags)]
    urls = "".join(f"<url><loc>{absolute_url(p)}</loc></url>" for p in paths)
    write("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n'
                         f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n')


LETTERS_DIR = ROOT / "letters"


def build_letters():
    """Letters: standalone pages with their own theme, at /letters/<slug>/.
    Built ONLY for the local preview (python build.py serve, or --letters).
    The deployed site never includes them. Note: the .md files are still readable in the public repo."""
    if not LETTERS_DIR.exists():
        return 0
    count = 0
    for file in sorted(LETTERS_DIR.glob("*.md")):
        meta, body = parse_front_matter(file.read_text(encoding="utf-8"), file)
        title = meta.get("title", file.stem.replace("-", " ").title())
        verse = markdown.markdown(body, extensions=["extra", "smarty", "nl2br"], output_format="html5")
        page = f"""<!DOCTYPE html>
<html lang="{CONFIG.get('language', 'en')}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow, noarchive">
<meta name="referrer" content="no-referrer">
<title>{esc(title)}</title>
<link rel="stylesheet" href="{url('static/letters/letter.css')}">
</head>
<body>
<main class="letter">
  <h1>{esc(title)}</h1>
  <div class="flourish" aria-hidden="true">❀</div>
  <div class="verse">
{verse}
  </div>
  <div class="seal" aria-hidden="true"><span>T</span></div>
</main>
</body>
</html>
"""
        write(f"letters/{slugify(file.stem)}/index.html", page)
        count += 1
    return count


def build_editor():
    """The Writing Desk: a private editor page at /write/ (not linked, not indexed)."""
    template = (ROOT / "editor" / "write.html").read_text(encoding="utf-8")
    public_config = {k: CONFIG.get(k) for k in
                     ("title", "site_url", "base_path", "github_repo", "github_branch", "words_per_minute")}
    page = (template.replace("{{CONFIG}}", json.dumps(public_config))
                    .replace("{{BASE}}", url())
                    .replace("{{TITLE}}", esc(CONFIG["title"])))
    write("write/index.html", page)


def related_posts(post, posts, exclude=(), limit=3):
    scored = []
    for other in posts:
        if other is post or other in exclude:
            continue
        shared = len(set(post["tags"]) & set(other["tags"]))
        if shared:
            scored.append((shared, other["date"], other))
    scored.sort(key=lambda s: (s[0], s[1]), reverse=True)
    return [s[2] for s in scored[:limit]]


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

def build(include_drafts=False, include_letters=False):
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    # Letters (and their theme) are never deployed: only the local preview builds them.
    ignore = None if include_letters else shutil.ignore_patterns("letters")
    shutil.copytree(STATIC_DIR, OUT / "static", ignore=ignore)
    (OUT / ".nojekyll").write_text("")  # tell GitHub Pages not to run Jekyll

    posts = load_posts(include_drafts)
    pages = load_pages()

    for i, post in enumerate(posts):
        newer = posts[i - 1] if i > 0 else None
        older = posts[i + 1] if i + 1 < len(posts) else None
        build_post(post, newer, older, related_posts(post, posts, exclude=[newer, older]))

    build_home(posts)
    build_archive(posts)
    build_tags(posts)
    build_pages(pages)
    build_404()
    build_editor()
    if include_letters:
        n = build_letters()
        print(f"Letters (local preview only): {n} at /letters/<name>/")
    build_feed(posts)
    build_sitemap(posts, pages)
    print(f"Built {len(posts)} posts and {len(pages)} pages into {OUT.relative_to(ROOT)}/")


def serve(port=8000):
    import functools
    import http.server

    CONFIG["base_path"] = "/"          # local preview always lives at the root
    CONFIG["site_url"] = f"http://localhost:{port}"
    build(include_drafts=True, include_letters=True)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(OUT))
    print(f"Previewing at http://localhost:{port}  (drafts included, Ctrl+C to stop)")
    http.server.ThreadingHTTPServer(("", port), handler).serve_forever()


def new_post(title):
    today = date.today().isoformat()
    slug = slugify(title)
    path = POSTS_DIR / f"{today}-{slug}.md"
    if path.exists():
        sys.exit(f"{path.name} already exists")
    path.write_text(f"""---
title: {title}
date: {today}
tags: []
description:
draft: true
---

Start writing here.
""", encoding="utf-8")
    print(f"Created posts/{path.name} (marked as draft — set `draft: false` to publish)")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["serve"]:
        serve()
    elif args[:1] == ["new"]:
        if len(args) < 2:
            sys.exit('Usage: python build.py new "Post title"')
        new_post(" ".join(args[1:]))
    else:
        build(include_drafts="--drafts" in args, include_letters="--letters" in args)
