# The Compound Journal

A personal blog built from scratch: Markdown posts, one Python build script, hosted free on GitHub Pages.

## How it works

```
posts/        one Markdown file per entry (kept forever)
pages/        standalone pages, like About
static/       CSS, favicon, and your images
build.py      turns everything into a website in _site/
config.json   blog name, tagline, your GitHub URL
.github/      the automatic deploy (runs on every push)
```

## One-time setup

1. **Create the repo.** On GitHub, create a new public repository named exactly
   `thandav27.github.io`. That name makes the blog live at
   `https://thandav27.github.io`.
2. **Edit `config.json`.** Replace `YOUR-GITHUB-USERNAME` in `site_url`.
3. **Push the code.** From this folder:
   ```bash
   git init
   git add .
   git commit -m "Start The Compound Journal"
   git branch -M main
   git remote add origin https://github.com/thandav27/thandav27.github.io.git
   git push -u origin main
   ```
4. **Turn on Pages.** In the repo: Settings → Pages → Build and deployment →
   Source: **GitHub Actions**.

The Actions tab will show a build running. A minute later the blog is live.

> Using a different repo name (e.g. `blog`)? Then the site lives at
> `https://thandav27.github.io/blog/`, so set `"base_path": "/blog/"` in
> `config.json`.

## Writing in the browser: The Writing Desk

Open **`https://thandav27.github.io/write/`** on any device. Type a title, themes,
a one-line description and the entry itself, check it under **Preview**, then press
**Publish ❦**. The entry is saved to this repo and the site is live again about a minute later.

- **Save as draft** stores it on GitHub without showing it on the site.
- **Load my entries** lets you open any past entry, fix it, and publish the update.
  Its web address never changes, even if you rename it.
- Everything you type is autosaved in the browser, so closing the tab loses nothing.

**One-time connection:** the desk needs a GitHub access token. Create a
[fine-grained token](https://github.com/settings/personal-access-tokens/new) with
*Repository access → Only select repositories → this repo* and
*Permissions → Contents → Read and write* (nothing else), then paste it under
"Connection to GitHub" on the desk. It is stored only in that browser.
Anyone can open the /write/ page, but nobody can publish without your token.
Use the desk only on your own devices, and press "Forget token" if you ever use a shared one.

## Writing a post from your computer

```bash
python build.py new "What I learned from moving countries"
```

This creates `posts/2026-12-10-what-i-learned-from-moving-countries.md`
as a draft. Write, then change `draft: true` to `draft: false`.

The top of every post looks like this:

```
---
title: What I learned from moving countries
date: 2026-12-10
tags: [change, experiences]
description: One line shown on the home page and in link previews.
draft: false
---
```

## Previewing locally

```bash
pip install -r requirements.txt
python build.py serve
```

Open http://localhost:8000. Drafts show up here (with a "draft" badge) but never on the live site.

## Publishing

```bash
git add .
git commit -m "New post: ..."
git push
```

That's it. GitHub rebuilds and redeploys automatically.

## What readers get

- Home page with the latest entries
- **Archive** of every post ever written, grouped by year
- **Themes** (tags), each with its own page
- Older / newer links and "you might also like" on every post
- Permanent URLs: `/posts/<slug>/`
- RSS feed at `/feed.xml`, plus a sitemap for search engines
- Parchment theme by default, dark green theme via the ☾ toggle

## Design

"Old Almanac": IM Fell English (a digitised 17th-century type) for titles, EB Garamond for reading,
parchment and deep green, with a matching dark mode. Both fonts are bundled in `static/fonts/`
(SIL Open Font License), so the site makes no requests to Google or any other third party.
Colours live at the top of `static/style.css` if you ever want to tweak them.

## Letters (hidden pages)

`letters/` holds personal pieces with their own theme (`static/letters/`: Pinyon Script +
Cormorant Garamond, letter paper and a wax seal). Each one is published at
`https://thandav27.github.io/letters/<name>/` (e.g. `/letters/to-my-first-love/`) but is never
linked from the journal: not in the menu, home page, Entries, Themes, RSS feed or sitemap, and
search engines are asked not to list it. Only people you give the address to will find it.

Heads-up: this repository is public, so the text in `letters/` can also be read on GitHub.
