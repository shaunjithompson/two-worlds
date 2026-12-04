# Two Worlds

Personal site for Shaun Ji-Thompson: music for wind band, and journeys made overland.

Plain HTML, CSS and JavaScript on GitHub Pages. One small Python build script (`tools/build.py`) writes content into the pages; GitHub runs it for you.

## Pages

| File | Page |
|---|---|
| `index.html` | Home: Music / Travel switch, works list, interactive dot map, essays |
| `atlas.html` | Full-screen map |
| `georgia-2015.html`, `armenia-2015.html` | Photo essays |
| `beyond-the-darial-pass.html`, `forlop.html`, `a-la-cote-de-la-mer-de-gegham.html`, `koncert-elegia-kosciuszki.html`, `o-mar-novo.html` | Score pages, made from `templates/work.html`. A work with a `cover` gets the wide layout: cover and page preview, Listen, Solos (tabs with zoom, `js/work.js`), Instrumentation |
| `morocco-to-the-gambia.html` | Upcoming journey (older layout, to simplify) |
| `404.html` | Not-found page |

## Styles and scripts

| File | Used by |
|---|---|
| `css/base.css` | Every page, loaded first. Colours, type scale, fonts, focus ring, skip link. **Change colours here only.** |
| `css/map.css` | The dot map, shared by the home Travel side and `atlas.html` |
| `css/home.css` | `index.html` |
| `css/atlas.css` | `atlas.html` page layout |
| `css/essay.css` | Every photo essay |
| `js/home.js`, `js/dots.js` | The dot map on home and atlas. One dot per country: the `PLACES` list at the top of `js/home.js`. `js/dots.js` is made by the build from the coastlines in `tools/land.json` |
| `js/essay.js` | Every photo essay: carousels, stop guide, map links, feedback form |
| `js/player.js` | The recording player on score pages: play/pause, a waveform to scrub, time. Without JavaScript the browser's own audio controls show |

Design rules: black ground, paper `#F1EEE7`, Japanese indigo `#21364F`, oxide red. Newsreader for display, Inter Tight for everything else, IBM Plex Mono once per page (class `mono-keep`). The class `mono` is a small Inter Tight label, despite its name.

## Content

Everything the map and the score pages show comes from `content/`, linked by id. Edit it in Pages CMS; the build does the rest.

| File | What it holds |
|---|---|
| `content/places.json` | One dot per country: name, position, preview photos; the next journey's route |
| `content/works/<id>.json` | One per piece: title, year, instrumentation, programme note, the places it's about, score price and links. A work with a `page` gets a score page made from `templates/work.html` |
| `content/journeys/<slug>.json` | One per photo essay; names its `place` and its `music.work` |

- **Journeys:** `content/journeys/<slug>.json`, edited in Pages CMS (pagescms.org, sign in with GitHub). Each stop and photo carries an ISO date; stops are sorted by date.
- **Recordings:** put the MP3 in `assets/audio/` (e.g. `assets/audio/forlop.mp3`) and set the work's `listen.audio` to it, in Pages CMS or the JSON. The build reads its length and waveform with ffmpeg once and keeps them beside it as `assets/audio/<name>.json`.
- **Photos:** `assets/*.jpg` at 2000 px, made with `tools/photo.py`. The build adds 800 and 1400 px WebP copies in `assets/sized/`.

## Checks

`python3 tools/check.py` (after the build) checks the content, every date and every link on the site. On a pull request GitHub also takes screenshots of every page on a phone and a desktop and compares them with main: see the PR's Checks tab (`.github/workflows/checks.yml`).

## Build

```
python3 tools/build.py
```

It writes each essay's stops from its JSON into the HTML (so the essays work without JavaScript and search engines can read them), makes the smaller photo sizes, adds width/height/srcset to every image, and writes `sitemap.xml`. It is safe to run any number of times.

`.github/workflows/build.yml` runs it on every push to `main` that touches content, photos or pages, and commits the result. So an edit in Pages CMS reaches the page by itself a minute or so later.

**A new essay:** copy `georgia-2015.html` to `<slug>.html`, set the title, map and `data-native-lang` / `data-mini` on `<body>`, add `content/journeys/<slug>.json` and a matching block in `.pages.yml`, add the page to `PAGES` in `tools/build.py`, then build.

## Preview locally

```
python3 -m http.server 8000
```

Then open http://localhost:8000.
