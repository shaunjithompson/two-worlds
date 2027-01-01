"""Two Worlds build — run after changing photos or content/journeys/*.json.

    python3 tools/build.py

GitHub runs this automatically on every push to main (.github/workflows/build.yml),
so edits made in Pages CMS end up in the pages without anyone running it by hand.

What it does (all steps are safe to repeat):
  1. Photo sizes: for every assets/*.jpg, writes assets/sized/<name>-800.webp and -1400.webp.
  2. Essays: writes each journey's stops, dates, music card and before/after links from
     content/journeys/<slug>.json into <slug>.html, between <!-- diary:start --> and <!-- diary:end -->.
     The page is complete without JavaScript, and search engines can read it.
     Also writes "Read next" (between <!-- related:start --> and <!-- related:end -->): other essays ranked
     by distance on the map, same year, a score, newly published. js/essay.js puts ones the reader hasn't opened first.
     Also writes the Essays list on the home page, newest published first; a new journey gets its card automatically.
  3. Images on every page: adds width/height (no layout jump), srcset/sizes (phones get the
     small file), fetchpriority="high" on the first image, loading="lazy" after the third.
     Add data-keep to an <img> to leave it alone; data-sizes="…" to set its sizes.
  4. sitemap.xml, from the pages listed in PAGES.
  5. Map dots: js/dots.js, the land dots for the home and atlas map, from tools/land.json
     (so phones don't have to work them out on every visit).
  6. Score pages: one page per work with a "page" in content/works/<id>.json, from templates/work.html.
  8. feed.xml: an RSS feed of published essays and works, newest first, so people can follow the site
     in Slack (/feed subscribe https://shaunjithompson.com/feed.xml), a feed reader or Claude. Every page
     gets a <link rel="alternate"> to it. A work's date is its "published" (YYYY-MM-DD), else 1 January of its year.
  9. api/content.json: every published essay (stops, captions, dates, photos) and every work, in one public file
     for the Claude connector in mcp/ and other agents. [BRACKETED] placeholders are left out. Each essay photo
     also gets a small assets/sized/<name>-480.webp, the copy the connector shows inside Claude.
  10. Visit counts: the Cloudflare Web Analytics snippet on every page.
  7. Map places: js/places.js (the dots, previews and links) and a plain list of the same links inside
     the map on index.html and atlas.html (between <!-- places:start --> and <!-- places:end -->),
     all worked out from content/places.json, content/works/*.json and content/journeys/*.json.

Content is linked by id: a journey names its "place" and its "music": {"work": <id>}; a work lists its
"places". tools/check.py checks those links, dates and every link on the site.
"""
import html, json, os, re, sys
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://shaunjithompson.com/'
WIDTHS = (800, 1400)
PAGES = ['index.html', 'atlas.html', 'portugal-2015.html', 'georgia-2015.html', 'armenia-2015.html',
         'iran-2015.html', 'uzbekistan-2015.html', 'mongolia-2023.html', 'morocco-2026.html', 'mauritania-2026.html', 'senegal-gambia-2026.html', 'turkmenistan-2015.html', 'turkey-2015.html',
         'a-la-cote-de-la-mer-de-gegham.html', 'beyond-the-darial-pass.html', 'west-africa-2026-27.html',
         'da-gama.html', 'esfero-armilar.html', 'follow.html']
# Study pages: one level below a photo essay. content/articles/<slug>.json + a hand-made <slug>.html.
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
          'September', 'October', 'November', 'December']

p = lambda *a: os.path.join(ROOT, *a)


# ---------- content ----------
def load(*a):
    with open(p(*a), encoding='utf-8') as f:
        return json.load(f)

def content():
    """Everything in content/, linked: places by id, works by id, journeys by slug."""
    places = {pl['id']: pl for pl in load('content', 'places.json')['places']}
    works = {}
    for f in sorted(os.listdir(p('content', 'works'))):
        if f.endswith('.json'):
            w = load('content', 'works', f); works[w['id']] = w
    journeys = {}
    for f in sorted(os.listdir(p('content', 'journeys'))):
        if f.endswith('.json'):
            j = load('content', 'journeys', f); j['slug'] = f[:-5]; journeys[j['slug']] = j
    return places, works, journeys

def articles():
    d = p('content', 'articles')
    if not os.path.isdir(d):
        return []
    return [dict(load('content', 'articles', f), slug=f[:-5]) for f in sorted(os.listdir(d)) if f.endswith('.json')]

def work_url(w):
    """A work's own page, or its row in the works list on the home page until it has one."""
    return w['page'] if w.get('page') else f'index.html#{w["row"]}'
esc = lambda t: html.escape(str(t if t is not None else ''), quote=True)


# ---------- 1. photo sizes ----------
_dims = {}
def dims(src):
    if src not in _dims:
        with Image.open(p(src)) as im:
            _dims[src] = im.size
    return _dims[src]

def sized(src, w):
    stem = os.path.splitext(os.path.basename(src))[0]
    return f'assets/sized/{stem}-{w}.webp'

def make_sizes():
    os.makedirs(p('assets', 'sized'), exist_ok=True)
    made = 0
    for f in sorted(os.listdir(p('assets'))):
        if not f.lower().endswith('.jpg'):
            continue
        src = f'assets/{f}'
        with Image.open(p(src)) as im:
            im = im.convert('RGB')
            for w in WIDTHS:
                out = p(sized(src, w))
                if w >= im.width or (os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(p(src))):
                    continue
                im.resize((w, round(im.height * w / im.width)), Image.LANCZOS).save(out, 'WEBP', quality=80, method=6)
                made += 1
    return made


# ---------- 2. essays ----------
def fmt(d):
    parts = str(d or '').split('-')
    y = parts[0] if parts else ''
    m = MONTHS[int(parts[1]) - 1] if len(parts) > 1 and parts[1] else ''
    day = str(int(parts[2])) + ' ' if len(parts) > 2 and parts[2] else ''
    return (day + m + ' ' + y).strip()

def span(a, b):
    y1, m1, d1 = a.split('-'); y2, m2, d2 = b.split('-')
    if y1 == y2 and m1 == m2:
        return f'{int(d1)}–{int(d2)} {MONTHS[int(m1) - 1]} {y1}'
    return f'{fmt(a)} – {fmt(b)}'

slugify = lambda t: re.sub(r'^-|-$', '', re.sub(r'[^a-z]+', '-', str(t or '').lower()))

def order(stops):
    """Sort by date. A month-only date ("2015-08") is neither before nor after a full date in that month: keep written order."""
    dates = lambda st: sorted(ph['date'] for ph in st.get('photos') or [] if ph and ph.get('date'))
    key = lambda st: st['date'] if st.get('date') and len(st['date']) >= 10 else ((dates(st) or [st.get('date') or ''])[0])
    items = list(enumerate(stops))
    import functools
    def cmp(a, b):
        x, y = key(a[1]), key(b[1])
        if not x or not y or x.startswith(y) or y.startswith(x):
            return a[0] - b[0]
        return -1 if x < y else 1
    out = [s for _, s in sorted(items, key=functools.cmp_to_key(cmp))]
    for st in out:
        ds = dates(st)
        st['_when'] = span(ds[0], ds[-1]) if len(ds) > 1 and ds[0] != ds[-1] else fmt(ds[0] if ds else st.get('date'))
    return out

def img(ph, lazy):
    return f'<img src="{esc(ph["src"].lstrip("/"))}" alt="{esc(ph.get("alt"))}"' + (' loading="lazy"' if lazy else '') + '>'

def diary(data, lang):
    singles = ['feature', 'offset', 'inset', 'offset flip']
    n = k = 0; last = ''; out = []
    for st in order(data.get('stops') or []):
        ph = [x for x in st.get('photos') or [] if x and x.get('src')]
        if not ph:
            continue  # stops without photos stay hidden
        n += 1
        cap = f'<p class="line"><span>{esc(st["caption"])}</span></p>' if st.get('caption') else ''
        ln = st.get('link')
        if ln and ln.get('url'):
            cap += f'<p class="line"><span><a href="{esc(ln["url"])}">{esc(ln.get("text"))}</a></span></p>'
        def carousel(lst):
            return ('<div class="carousel reveal"><div class="track" tabindex="0" role="group" aria-label="' + esc(st['place']) + ' photos, scroll sideways">' +
                    ''.join('<figure>' + img(x, True) + '</figure>' for x in lst) + '</div>' +
                    '<div class="c-ctrl" hidden><span class="mono count">1 / ' + str(len(lst)) + '</span><span class="c-btns">'
                    '<button type="button" class="prev" aria-label="Previous photo">←</button>'
                    '<button type="button" class="next" aria-label="Next photo">→</button></span></div></div>')
        if len(ph) >= 3:  # lead photo large, then the rest as a pair (2) or a carousel (3+)
            lead = next((x for x in ph if x.get('lead')), ph[0]); rest = [x for x in ph if x is not lead]
            kind = 'lead'
            body = (f'<div class="photos lead-photo reveal">{img(lead, n > 1)}</div>{cap}' +
                    (f'<div class="photos rest pair-grid reveal">{"".join(img(x, True) for x in rest)}</div>' if len(rest) == 2
                     else f'<div class="rest">{carousel(rest)}</div>'))
        elif len(ph) == 2:
            kind = 'pair'
            body = f'<div class="photos reveal">{"".join(img(x, n > 1) for x in ph)}</div>{cap}'
        else:
            kind = singles[k % 4]
            if kind == last:
                k += 1; kind = singles[k % 4]
            k += 1
            pics = f'<div class="photos reveal">{"".join(img(x, n > 1) for x in ph)}</div>'
            body = f'<div class="body">{cap}{pics}</div>' if kind.startswith('offset') else pics + cap
        last = kind
        sid = slugify(st['place'])
        note = ''
        if st.get('note') and st['note'].get('paras'):
            note = ('<aside class="context wrap reveal"><p class="mono">Context</p><h3>' + esc(st['note'].get('title', '')) + '</h3>' +
                    ''.join(f'<p>{esc(t)}</p>' for t in st['note']['paras']) + '</aside>')
        native = f'<span class="native" lang="{lang}">{esc(st["native"])}</span>' if st.get('native') else ''
        head = (f'<header class="plate-head"><span class="num">{n:02d}</span><div class="place"><h2>{esc(st["place"])}</h2>'
                f'<a class="to-map mono" href="#route" data-stop="{sid}">Map ↑</a></div>{native}'
                f'<span class="meta mono"><span>{esc(st.get("country"))}</span><span>{esc(st["_when"])}</span></span></header>')
        out.append(f'{note}<section class="plate wrap {kind}" id="stop-{sid}" data-stop="{sid}" data-name="{esc(st["place"])}" '
                   f'data-native="{esc(st.get("native", ""))}">' + head + body + '</section>')
    return '\n'.join(out), n

def set_text(s, attr, value):
    """Replace the text of every element carrying attr (e.g. data-k="title" or id="stop-count")."""
    if value in (None, ''):
        return s
    return re.sub(r'(<(\w+)\b[^>]*\b' + re.escape(attr) + r'[^>]*>)[^<]*(</\2>)', lambda m: m.group(1) + esc(value) + m.group(3), s)

def set_attr(s, ident, name, value):
    if not value:
        return s
    def fix(m):
        tag = m.group(0)
        if re.search(r'\b' + name + r'="', tag):
            return re.sub(r'\b' + name + r'="[^"]*"', f'{name}="{esc(value)}"', tag)
        return tag[:-1] + f' {name}="{esc(value)}">'
    return re.sub(r'<\w+\b[^>]*\bid="' + ident + r'"[^>]*>', fix, s)

def build_essay(slug):
    path = p(f'{slug}.html')
    if not os.path.exists(path):
        return None
    data = JOURNEYS[slug]
    s = open(path, encoding='utf-8').read()
    lang = (re.search(r'data-native-lang="([^"]*)"', s) or [None, ''])[1]
    stops = order(data.get('stops') or [])
    for k in ('title', 'titleNative', 'subtitle', 'standfirst', 'leg'):
        s = set_text(s, f'data-k="{k}"', data.get(k))
    s = set_text(s, 'data-k="date"', fmt(data.get('date')))
    if data.get('published'):
        s = set_text(s, 'data-k="published"', fmt(data['published'][:7]))
    if (data.get('cover') or {}).get('src'):
        s = set_attr(s, 'cover', 'src', data['cover']['src'].lstrip('/'))
        s = set_attr(s, 'cover', 'alt', data['cover'].get('alt', ''))
    shown = [st for st in stops if any(ph and ph.get('src') for ph in st.get('photos') or [])]
    s = set_text(s, 'id="stop-count"', str(len(shown)))
    s = set_text(s, 'id="stop-list"', ' · '.join(st['place'] for st in shown))
    m = data.get('music')
    if m:
        w = WORKS[m['work']]
        s = set_text(s, 'id="music-link"', w['title'])
        s = set_attr(s, 'music-link', 'href', work_url(w))
        s = set_attr(s, 'music-btn', 'href', work_url(w))
        s = set_text(s, 'id="music-blurb"', m.get('blurb') or w.get('about'))
        s = set_text(s, 'id="music-year"', w['year'])
        cov = w.get('cover') or {}
        inner = (f'<a class="score-cover" href="{esc(work_url(w))}" tabindex="-1" aria-hidden="true">'
                 f'<img src="{esc(cov["src"])}" alt="" data-sizes="160px"></a>') if cov.get('src') else ''
        s = re.sub(r'(<!-- score-cover:start -->).*?(<!-- score-cover:end -->)', lambda mm: mm.group(1) + inner + mm.group(2), s, flags=re.S)
    for k, pre, post, word in (('before', '← ', '', 'Before'), ('after', '', ' →', 'After')):
        v = data.get(k)
        if not v:
            continue
        inner = f'<span class="mono">{word} · {esc(v.get("country"))}</span>' + (
            f'<a class="serif" href="{esc(v["url"])}">{pre}{esc(v.get("place"))}{post}</a>' if v.get('url')
            else f'<span class="serif">{esc(v.get("place"))} <span class="soon">· coming soon</span></span>')
        s = re.sub(r'(<div id="' + k + r'">).*?(</div>)', lambda mm: mm.group(1) + inner + mm.group(2), s, flags=re.S)
    html_, n = diary(data, lang)
    s = re.sub(r'(<!-- diary:start -->).*?(<!-- diary:end -->)', lambda mm: mm.group(1) + '\n' + html_ + '\n' + mm.group(2), s, flags=re.S)
    if '<!-- related:start -->' not in s and '<nav class="wrap more"' in s:
        s = s.replace('<nav class="wrap more"', '<!-- related:start --><!-- related:end -->\n\n<nav class="wrap more"', 1)
    s = re.sub(r'(<!-- related:start -->).*?(<!-- related:end -->)', lambda mm: mm.group(1) + related_html(slug) + mm.group(2), s, flags=re.S)
    open(path, 'w', encoding='utf-8').write(s)
    return n


# ---------- 2c. essays on the home page ----------
def home_essays():
    """The Essays list on index.html (between <!-- essays:start --> and <!-- essays:end -->), newest published first.
    A hand-made card (<article ... id="essay-<place>">) already on the page is kept as it is; a published journey
    without one gets a card made from its JSON (cover, one photo per stop, card.blurb or standfirst, its stops).
    A journey with a "leg" and "legUrl" (e.g. West Africa, 2026–27) gets a link to that journey page.
    The first card is labelled Latest essay."""
    s = open(p('index.html'), encoding='utf-8').read()
    m = re.search(r'(<!-- essays:start -->)(.*?)(<!-- essays:end -->)', s, re.S)
    if not m:
        return 0
    have = {a.group(1): a.group(0) for a in re.finditer(r'\s*<article class="essay card" id="essay-([a-z-]+)".*?</article>', m.group(2), re.S)}
    short = lambda d: (MONTHS[int(d[5:7]) - 1][:3] + ' ' + d[:4]) if d and len(d) >= 7 else (d or '')[:4]
    arrow = '<svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg>'
    pos = list(have)  # cards already on the page keep their order among equal dates
    js = sorted((j for j in JOURNEYS.values() if j.get('published')), key=lambda j: (pos.index(j.get('place')) if j.get('place') in pos else -1))
    js.sort(key=lambda j: j['published'], reverse=True)
    cards = []
    for i, j in enumerate(js):
        cid, url = j.get('place') or j['slug'], f'{j["slug"]}.html'
        kick = ('Latest essay · ' if i == 0 else '') + 'Travelled ' + short(j['date'])
        kcls = 'mono-keep k-red' if i == 0 else 'label k-red'
        if cid in have:
            card = re.sub(r'<span class="[^"]*k-red">[^<]*</span>', f'<span class="{kcls}">{esc(kick)}</span>', have[cid].strip(), count=1)
        else:
            stops = order(j.get('stops') or [])
            cov = (j.get('cover') or {}).get('src', '').lstrip('/')
            pics = [(cov, next((st['place'] for st in stops if any(ph.get('src') == j['cover']['src'] for ph in st['photos'])), stops[-1]['place'] if stops else ''))] if cov else []
            for st in stops:
                ph = next((x for x in st.get('photos') or [] if x.get('lead')), (st.get('photos') or [None])[0])
                if ph and ph['src'] != cov:
                    pics.append((ph['src'].lstrip('/'), st['place']))
            pics = pics[:5]
            sz = 'data-sizes="(min-width: 1000px) 640px, 100vw"'
            imgs = ''.join(f'<img {sz}{" class=\"on\"" if k == 0 else ""} src="{esc(src)}" alt="{esc(j["cover"].get("alt", "")) if k == 0 else ""}">' for k, (src, _) in enumerate(pics))
            leg = (f'\n          <p class="label"><a href="{esc(j["legUrl"])}">Part of {esc(j["leg"])} →</a></p>' if j.get('leg') and j.get('legUrl') else '')
            card = (f'<article class="essay card" id="essay-{cid}" data-travelled="{j["date"][:4]}">\n'
                    f'        <a class="roll" href="{url}" aria-label="{esc(j["title"])} — read the photo essay" data-names="{esc("|".join(n for _, n in pics))}">\n'
                    f'          {imgs}\n          <span class="roll-dots" aria-hidden="true"></span>\n'
                    f'          <span class="roll-cap label" aria-hidden="true">{esc(pics[0][1] if pics else "")}</span>\n        </a>\n'
                    f'        <div class="body">\n          <span class="{kcls}">{esc(kick)}</span>\n          <h3>{esc(j["title"])}</h3>\n'
                    f'          <p>{esc((j.get("card") or {}).get("blurb") or j.get("standfirst"))}</p>\n'
                    f'          <p class="stopline label">{esc(" · ".join(st["place"] for st in stops))}</p>{leg}\n'
                    f'          <a class="btn" href="{url}">Read the photo essay {arrow}</a>\n        </div>\n      </article>')
        cards.append((j['published'], '      ' + card))
    for a in articles():
        url, pics = f'{a["slug"]}.html', a['photos']
        imgs = ''.join(f'<img data-sizes="(min-width: 1000px) 640px, 100vw"{" class=\"on\"" if k == 0 else ""} src="{esc(src)}" alt="{esc(a["cover"]["alt"]) if k == 0 else ""}">' for k, src in enumerate(pics))
        cards.append((a['published'],
            f'      <article class="essay card special" id="article-{a["slug"]}">\n'
            f'        <a class="roll" href="{url}" aria-label="{esc(a["title"])} — read the article" data-names="">\n'
            f'          {imgs}\n          <span class="roll-dots" aria-hidden="true"></span>\n'
            f'          <span class="roll-cap label" aria-hidden="true"></span>\n        </a>\n'
            f'        <div class="body">\n          <span class="label kind">Article · {esc(a["country"])} · {short(a["date"])}</span>\n'
            f'          <h3>{esc(a["title"])}</h3>\n          <p>{esc(a["blurb"])}</p>\n'
            f'          <a class="btn" href="{url}">Read the article {arrow}</a>\n        </div>\n      </article>'))
    cards = [c for _, c in sorted(cards, key=lambda c: c[0], reverse=True)]
    t = s[:m.start(2)] + '\n' + '\n'.join(cards) + '\n      ' + s[m.end(2):]
    if t != s:
        open(p('index.html'), 'w', encoding='utf-8').write(t)
    return len(cards)


# ---------- 2b. read next ----------
RELATED_KEPT = 5  # essays in the carousel (js/essay.js puts unread ones first)

def _km(a, b):
    from math import radians, sin, cos, asin, sqrt
    la1, lo1, la2, lo2 = map(radians, (a['lat'], a['lon'], b['lat'], b['lon']))
    h = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
    return 12742 * asin(sqrt(h))

def related(slug):
    """Other published essays, best first: near on the map, same year on the road, a score to go with it,
    newly published. The essays already linked as Before/After are left out."""
    j = JOURNEYS[slug]; here = PLACES.get(j.get('place'))
    linked = {((j.get(k) or {}).get('url') or '').split('#')[0][:-5] for k in ('before', 'after')}
    newest = max((o['published'] for o in JOURNEYS.values() if o.get('published')), default='')
    out = []
    for o in JOURNEYS.values():
        if o['slug'] in linked | {slug} or not o.get('published'):
            continue
        there = PLACES.get(o.get('place'))
        km = _km(here, there) if here and there else 20000
        why = 'Nearby' if km < 1500 else 'Same journey' if o['date'][:4] == j['date'][:4] else 'With a score' if o.get('music') else 'New' if o['published'] == newest else ''
        score = (3 / (1 + km / 1500) + (1 if o['date'][:4] == j['date'][:4] else 0)
                 + (.5 if o.get('music') else 0) + (.3 if o['published'] == newest else 0))
        out.append((score, o, why))
    return sorted(out, key=lambda t: (-t[0], t[1]['slug']))[:RELATED_KEPT]

def related_html(slug):
    cards = []
    for _, o, why in related(slug):
        c = o.get('cover') or {}
        cards.append(f'<li><a href="{o["slug"]}.html" data-slug="{o["slug"]}">'
                     f'<img src="{esc(c.get("src", "").lstrip("/"))}" alt="" data-sizes="(max-width: 700px) 100vw, 33vw">'
                     f'<span class="mono">{esc(o["title"])} · {o["date"][:4]}' + (f' · <b>{why}</b>' if why else '') + '</span>'
                     f'<span class="serif">{esc(o.get("subtitle"))}</span></a></li>')
    if not cards:
        return ''
    return ('\n<section class="wrap related" aria-labelledby="rel-h"><div class="rel-head"><h2 id="rel-h" class="mono">Read next</h2>'
            '<span class="rel-btns" hidden><button type="button" class="prev" aria-label="Previous">←</button>'
            '<button type="button" class="next" aria-label="Next">→</button></span></div>'
            '<ul tabindex="0" aria-label="Read next, scroll sideways">' + ''.join(cards) + '</ul></section>\n')


# ---------- 3. image attributes ----------
GEN = ('width', 'height', 'srcset', 'sizes', 'loading', 'fetchpriority', 'decoding')

def img_attrs(s):
    count = [0]
    def fix(m):
        tag = m.group(0)
        src = re.search(r'\bsrc="([^"]+)"', tag)
        if not src or not src.group(1).startswith('assets/') or not os.path.exists(p(src.group(1))) or 'data-keep' in tag:
            return tag
        src = src.group(1)
        sizes_given = re.search(r'\bdata-sizes="([^"]*)"', tag)
        for a in GEN:
            tag = re.sub(r'\s' + a + r'="[^"]*"', '', tag)
        count[0] += 1
        w, h = dims(src)
        extra = f' width="{w}" height="{h}"'
        if src.lower().endswith('.jpg'):
            set_ = [f'{sized(src, x)} {x}w' for x in WIDTHS if x < w and os.path.exists(p(sized(src, x)))]
            if set_:
                set_.append(f'{src} {w}w')
                extra += f' srcset="{", ".join(set_)}" sizes="{sizes_given.group(1) if sizes_given else "100vw"}"'
        # the first few images are at or near the top of the page: load them straight away
        extra += ' fetchpriority="high"' if count[0] == 1 else ('' if count[0] <= 3 else ' loading="lazy" decoding="async"')
        return re.sub(r'\s*/?>$', extra + '>', tag)
    return re.sub(r'<img\b[^>]*>', fix, s)


# ---------- 4. sitemap ----------
def sitemap():
    urls = ''.join(f'  <url><loc>{SITE}{"" if f == "index.html" else f}</loc></url>\n' for f in PAGES)
    open(p('sitemap.xml'), 'w').write(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n')


# ---------- 5. map dots ----------
# Same grid as the map in js/home.js: a dot every 1.25 degrees from 84°N to 58°S, odd rows shifted half a step.
STEP, LAT0, LAT1 = 1.25, 84, -58

def dots():
    data = json.load(open(p('tools', 'land.json'), encoding='utf-8'))
    def shapes(group):
        out = []
        for pts in data[group].values():
            xs, ys = pts[0::2], pts[1::2]
            out.append((pts, min(xs), min(ys), max(xs), max(ys)))
        return out
    def inside(x, y, pts):
        c, n = False, len(pts) // 2
        for i in range(n):
            j = (i + 1) % n
            x1, y1, x2, y2 = pts[2 * i], pts[2 * i + 1], pts[2 * j], pts[2 * j + 1]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                c = not c
        return c
    def hit(lst, x, y):
        return any(x0 <= x <= x1 and y0 <= y <= y1 and inside(x, y, pts) for pts, x0, y0, x1, y1 in lst)
    land, water = shapes('land'), shapes('water')
    rows, row, lat, total = [], 0, LAT0 - STEP / 2, 0
    while lat > LAT1:
        lon, i, runs, start = -180 + STEP / 2 + (STEP / 2 if row % 2 else 0), 0, [], None
        while lon < 180:
            on = hit(land, lon, lat) and not hit(water, lon, lat)
            if on and start is None:
                start = i
            if not on and start is not None:
                runs += [start, i - start]; start = None
            lon += STEP; i += 1
        if start is not None:
            runs += [start, i - start]
        if runs:
            rows.append([row] + runs); total += sum(runs[1::2])
        lat -= STEP; row += 1
    body = ',\n'.join(json.dumps(r, separators=(',', ':')) for r in rows)
    open(p('js', 'dots.js'), 'w').write(
        '/* Two Worlds — land dots for the map. Made by tools/build.py from tools/land.json; do not edit by hand.\n'
        '   Each row: [row number, start, count, start, count, ...]; row 0 is 84°N, a dot every 1.25°, odd rows shifted half a step. */\n'
        f'window.TW_DOTS = {{ step: {STEP}, lat0: {LAT0}, rows: [\n{body}\n] }};\n')
    return total


# ---------- 6. score pages ----------
def work_pages():
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    env = Environment(loader=FileSystemLoader(p('templates')), autoescape=select_autoescape(['html']), keep_trailing_newline=True)
    tpl, made = env.get_template('work.html'), []
    for w in WORKS.values():
        if not w.get('page'):
            continue
        journeys = [{'url': f'{j["slug"]}.html', 'cover': j['cover']['src'].lstrip('/'), 'country': j['title'],
                     'year': j['date'][:4], 'title': f'{j["title"]}, {j["subtitle"]}'}
                    for j in sorted(JOURNEYS.values(), key=lambda j: j['date'])
                    if (j.get('music') or {}).get('work') == w['id'] and j.get('published')]
        desc = f'{w["title"]} ({w["year"]}), for {w["forces"].lower()}, by Shaun Ji-Thompson. {w["about"]}'
        ld = {'@context': 'https://schema.org', '@type': 'MusicComposition', 'name': w['title'],
              'composer': {'@type': 'Person', 'name': 'Shaun Ji-Thompson', 'url': SITE},
              'dateCreated': w['year'], 'description': w['about'], 'url': SITE + w['page']}
        if w.get('lang'):
            ld['inLanguage'] = w['lang']
        if w.get('image'):
            ld['image'] = SITE + w['image']
        if w.get('recording'):
            ld['recordedAs'] = {'@type': 'MusicRecording', 'url': w['recording']}
        price = ((w.get('score') or {}).get('price') or '').replace('$', '').replace('A', '').strip()
        if re.fullmatch(r'\d+(\.\d\d)?', price):  # only once a real price is filled in
            ld['offers'] = {'@type': 'Offer', 'price': price, 'priceCurrency': 'AUD', 'url': SITE + w['page']}
        out = tpl.render(w=w, site=SITE, desc=desc, journeys=journeys,
                         places=[PLACES[i] for i in w.get('places', []) if i in PLACES],
                         jsonld=json.dumps(ld, ensure_ascii=False).replace('</', '<\\/'))
        open(p(w['page']), 'w', encoding='utf-8').write(out)
        made.append(w['page'])
        if w['page'] not in PAGES:
            PAGES.append(w['page'])
    return made


# ---------- 7. map places ----------
def map_places():
    """One dot per place, with what to show on the map worked out from the journeys and works that name it."""
    out = []
    for pl in PLACES.values():
        js = sorted((j for j in JOURNEYS.values() if pl['id'] in [j.get('place'), *j.get('alsoPlaces', [])] and j.get('published')), key=lambda j: j['date'], reverse=True)
        ws = sorted((w for w in WORKS.values() if pl['id'] in w.get('places', [])), key=lambda w: w['year'], reverse=True)
        ars = [a for a in articles() if a['place'] == pl['id']]
        kinds = (['special'] if ars else []) + (['been'] if js else []) + (['music'] if ws else []) + (['next'] if pl.get('next') else [])
        d = {'id': pl['id'], 'name': pl['name'], 'lon': pl['lon'], 'lat': pl['lat'], 'kinds': kinds, 'imgs': pl.get('photos') or [],
             'when': js[0]['date'] if js else (pl['next']['departs'] if pl.get('next') else ws[0]['year'] if ws else '')}
        if js:
            d['label'] = f'Travelled {fmt(js[0]["date"])} · Photo essay'
            d['essay'] = f'{js[0]["slug"]}.html'
        elif ars:
            d['label'] = f'Article · {fmt(ars[0]["date"])}'
            d['essay'], d['essayText'] = f'{ars[0]["slug"]}.html', 'Article'
            d['when'] = ars[0]['date']
        elif pl.get('next'):
            d['label'] = f'Next journey · Departs {pl["next"]["departs"]}'
            d['essay'], d['essayText'] = pl['next']['url'], 'About the journey'
        elif ws:
            d['label'] = f'Music · {ws[0]["forces"]} · {ws[0]["year"]}'
        if js and ars:  # a country with both keeps its travel dot and also links the article
            d['article'] = f'{ars[0]["slug"]}.html'
        if ws:
            d['music'], d['score'] = ws[0]['title'], work_url(ws[0])
            d['scoreText'] = 'Score' if ws[0].get('page') else 'The music'
        out.append(d)
    return out

def places_js(places):
    route = next((pl['next'].get('route') for pl in PLACES.values() if pl.get('next')), [])
    open(p('js', 'places.js'), 'w', encoding='utf-8').write(
        '/* Two Worlds — places on the map. Made by tools/build.py from content/; do not edit by hand. */\n'
        'window.TW_PLACES = [\n' + ',\n'.join(json.dumps(d, ensure_ascii=False) for d in places) + '\n];\n'
        f'window.TW_ROUTE_NEXT = {json.dumps(route)};\n'
        f'window.TW_ROUTE_TRAVELLED = {json.dumps(travelled_route())};\n')

def travelled_route():
    """The travelled route for the atlas: essays chained by their After links (Turkmenistan → Iran → …),
    one list of country-dot positions [lon, lat, lon, lat…] per unbroken chain. A gap (an After with no essay yet) ends a chain."""
    nxt = {}
    for slug, j in JOURNEYS.items():
        url = ((j.get('after') or {}).get('url') or '').split('#')[0]
        if url.endswith('.html') and url[:-5] in JOURNEYS:
            nxt[slug] = url[:-5]
    chains = []
    for slug in sorted(JOURNEYS, key=lambda s: JOURNEYS[s].get('date', '')):
        if slug in nxt.values() or slug not in nxt:
            continue  # not the start of a chain
        seen, pts, s = set(), [], slug
        while s and s not in seen:
            seen.add(s)
            for pid in [JOURNEYS[s].get('place'), *JOURNEYS[s].get('alsoPlaces', [])]:
                pl = PLACES.get(pid)
                if pl: pts += [pl['lon'], pl['lat']]
            s = nxt.get(s)
        if len(pts) >= 4:
            chains.append(pts)
    return chains

def place_index(places):
    """The same links as the map, as a plain list: for keyboards, screen readers, search engines and no-JavaScript."""
    rows = []
    for d in sorted(places, key=lambda d: ('next' in d['kinds'], d['when'])):
        links = []
        if d.get('essay'):
            links.append(f'<a href="{esc(d["essay"])}">{esc(d.get("essayText", "Photo essay"))}</a>')
        if d.get('article'):
            links.append(f'<a href="{esc(d["article"])}">Article</a>')
        if d.get('score'):
            links.append(f'<a href="{esc(d["score"])}">{d["scoreText"]}: <i>{esc(d["music"])}</i></a>')
        rows.append(f'      <li><span class="pi-name">{esc(d["name"])}</span><span class="pi-when">{esc(d["label"])}</span>{"".join(links)}</li>')
    block = '<nav class="place-index" aria-label="Places on the map">\n    <ul>\n' + '\n'.join(rows) + '\n    </ul>\n  </nav>'
    for f in ('index.html', 'atlas.html'):
        s = open(p(f), encoding='utf-8').read()
        t = re.sub(r'(<!-- places:start -->).*?(<!-- places:end -->)', lambda m: m.group(1) + '\n  ' + block + '\n  ' + m.group(2), s, flags=re.S)
        if t != s:
            open(p(f), 'w', encoding='utf-8').write(t)


def cache_bust():
    """Stamp every local stylesheet and script tag on every page with a short hash of the file's content
    (css/home.css?v=…), so phones fetch the new file after each change instead of keeping a cached copy."""
    import hashlib
    assets = [os.path.join(d, f) for d in ('css', 'js') for f in sorted(os.listdir(p(d))) if f.endswith(('.css', '.js'))]
    hashes = {f: hashlib.sha1(open(p(f), 'rb').read()).hexdigest()[:8] for f in assets}
    for page in sorted(os.listdir(ROOT)):
        if not page.endswith('.html'):
            continue
        s = open(p(page), encoding='utf-8').read(); t = s
        for f, h in hashes.items():
            t = re.sub(r'((?:src|href)=")' + re.escape(f) + r'(\?v=[0-9a-f]*)?"', lambda m, f=f, h=h: f'{m.group(1)}{f}?v={h}"', t)
        if t != s:
            open(p(page), 'w', encoding='utf-8').write(t)


# ---------- 8. RSS feed ----------
FEED_LINK = '<link rel="alternate" type="application/rss+xml" title="Shaun Ji-Thompson" href="https://shaunjithompson.com/feed.xml">'

def feed():
    from email.utils import format_datetime
    from datetime import datetime, timezone
    when = lambda d: format_datetime(datetime.strptime(d, '%Y-%m-%d').replace(hour=9, tzinfo=timezone.utc))
    items = [(j['published'], 'Travel', f'{j["title"]}, {j["subtitle"]}', j['slug'] + '.html',
              j.get('standfirst', ''), j['cover']['src'])
             for j in JOURNEYS.values() if j.get('published')]
    items += [(w.get('published') or f'{w["year"]}-01-01', 'Music', w['title'], w['page'], w['about'], w.get('image'))
              for w in WORKS.values() if w.get('page')]
    items += [(a['published'], 'Travel', a['title'], a['slug'] + '.html', a['blurb'], a['cover']['src']) for a in articles()]
    items.sort(key=lambda i: i[0], reverse=True)
    out = []
    for date, cat, title, page, desc, image in items:
        body = esc(desc) + (f'<p><img src="{SITE}{image.lstrip("/")}" alt=""></p>' if image else '')
        out.append(f'  <item>\n    <title>{esc(title)}</title>\n    <link>{SITE}{page}</link>\n'
                   f'    <guid isPermaLink="true">{SITE}{page}</guid>\n    <pubDate>{when(date)}</pubDate>\n'
                   f'    <category>{cat}</category>\n    <description>{esc(body)}</description>\n  </item>\n')
    open(p('feed.xml'), 'w', encoding='utf-8').write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n<channel>\n'
        '  <title>Shaun Ji-Thompson</title>\n'
        f'  <link>{SITE}</link>\n  <atom:link href="{SITE}feed.xml" rel="self" type="application/rss+xml"/>\n'
        '  <description>New photo essays and scores by Shaun Ji-Thompson.</description>\n  <language>en</language>\n'
        f'  <lastBuildDate>{when(items[0][0])}</lastBuildDate>\n' + ''.join(out) + '</channel>\n</rss>\n')
    for page in sorted(os.listdir(ROOT)):
        if page.endswith('.html'):
            s = open(p(page), encoding='utf-8').read()
            if 'application/rss+xml' not in s and '</head>' in s:
                open(p(page), 'w', encoding='utf-8').write(s.replace('</head>', FEED_LINK + '\n</head>', 1))
    return len(items)


# ---------- 9. agent data ----------
AGENT_W = 480

def _clean(v):
    """Drop [PLACEHOLDER] text so unfinished facts never reach an agent."""
    if isinstance(v, str):
        return None if re.search(r'\[[^\]]*\]', v) or not v.strip() else v
    if isinstance(v, list):
        return [x for x in (_clean(i) for i in v) if x not in (None, [], {})]
    if isinstance(v, dict):
        out = {k: _clean(x) for k, x in v.items()}
        return {k: x for k, x in out.items() if x not in (None, [], {})}
    return v

def _agent_photo(src):
    src = src.lstrip('/')
    out = sized(src, AGENT_W)
    if not os.path.exists(p(out)) or os.path.getmtime(p(out)) < os.path.getmtime(p(src)):
        with Image.open(p(src)) as im:
            im = im.convert('RGB'); im.thumbnail((AGENT_W, AGENT_W * 2), Image.LANCZOS)
            im.save(p(out), 'WEBP', quality=72, method=6)
    return out

def agent_data():
    journeys = []
    for j in sorted(JOURNEYS.values(), key=lambda j: j['date']):
        if not j.get('published'):
            continue
        work = WORKS.get((j.get('music') or {}).get('work'))
        journeys.append(_clean({
            'id': j['slug'], 'country': j['title'], 'title': f'{j["title"]}, {j["subtitle"]}',
            'travelled': j['date'], 'published': j['published'], 'leg': j.get('leg'), 'summary': j.get('standfirst'),
            'url': SITE + j['slug'] + '.html', 'cover': SITE + j['cover']['src'].lstrip('/'),
            'score': {'title': work['title'], 'url': SITE + work['page']} if work and work.get('page') else None,
            'stops': [{'place': st['place'], 'nativeName': st.get('native'), 'country': st.get('country'), 'date': st.get('date'),
                       'caption': st.get('caption'),
                       'photos': [{'url': SITE + ph['src'].lstrip('/'), 'small': SITE + _agent_photo(ph['src']),
                                   'alt': ph.get('alt'), 'date': ph.get('date')} for ph in st.get('photos', [])]}
                      for st in order(j['stops'])]}))
    works = []
    for w in sorted(WORKS.values(), key=lambda w: w['year'], reverse=True):
        if not w.get('page'):
            continue
        price = (w.get('score') or {}).get('price')
        works.append(_clean({
            'id': w['id'], 'title': w['title'], 'year': w['year'], 'published': w.get('published'), 'forces': w.get('forces'),
            'duration': w.get('duration'), 'grade': w.get('grade'), 'premiere': w.get('premiere'), 'about': w.get('about'),
            'programmeNote': w.get('note'), 'instrumentation': w.get('instrumentation'),
            'price': price, 'url': SITE + w['page'], 'cover': SITE + w['image'] if w.get('image') else None,
            'places': [PLACES[i]['name'] for i in w.get('places', []) if i in PLACES],
            'essays': [SITE + j['slug'] + '.html' for j in JOURNEYS.values()
                       if (j.get('music') or {}).get('work') == w['id'] and j.get('published')]}))
    data = {'site': SITE, 'name': 'Shaun Ji-Thompson', 'feed': SITE + 'feed.xml',
            'about': 'Composer for wind band, overland traveller and product founder, based in Sydney.',
            'contact': {'email': 'shaunjithompson@gmail.com', 'linkedin': 'https://www.linkedin.com/in/shaun-ji-thompson/'},
            'journeys': journeys, 'works': works}
    os.makedirs(p('api'), exist_ok=True)
    with open(p('api', 'content.json'), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return len(journeys), len(works)


PLACES, WORKS, JOURNEYS = content()

# ---------- 10. visit counts ----------
# Cloudflare Web Analytics: no cookies. The token is public (it is in every page).
ANALYTICS = """<!-- Cloudflare Web Analytics --><script type='module' src='https://static.cloudflareinsights.com/beacon.min.js' data-cf-beacon='{"token": "c2fc31191f6843099cb9f75851daa59b"}'></script><!-- End Cloudflare Web Analytics -->"""

def analytics():
    """Adds the snippet to every page at the root (not demos/, which are shown inside other pages)."""
    for f in sorted(os.listdir(ROOT)):
        if f.endswith('.html'):
            with open(p(f), encoding='utf-8') as fh:
                s = fh.read()
            if 'static.cloudflareinsights.com' not in s:
                with open(p(f), 'w', encoding='utf-8') as fh:
                    fh.write(s.replace('</body>', ANALYTICS + '\n</body>', 1))


if __name__ == '__main__':
    print('photo sizes made:', make_sizes())
    print('score pages:', ', '.join(work_pages()))
    places = map_places(); places_js(places); place_index(places)
    print('map places:', len(places))
    for f in sorted(os.listdir(p('content', 'journeys'))):
        if f.endswith('.json'):
            print('essay', f[:-5], 'stops:', build_essay(f[:-5]))
    print('home essays:', home_essays())
    for f in sorted(os.listdir(ROOT)):
        if f.endswith('.html'):
            s = open(p(f), encoding='utf-8').read()
            t = img_attrs(s)
            if t != s:
                open(p(f), 'w', encoding='utf-8').write(t)
    PAGES.extend(f'{a["slug"]}.html' for a in articles() if f'{a["slug"]}.html' not in PAGES)
    sitemap()
    print('feed items:', feed())
    print('agent data (journeys, works):', agent_data())
    print('map dots:', dots())
    cache_bust()
    analytics()
    print('done')
