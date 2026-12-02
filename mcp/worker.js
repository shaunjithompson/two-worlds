// Shaun Ji-Thompson — Claude connector (remote MCP server, read-only, no sign-in).
// Serves the photo essays and scores published on shaunjithompson.com, from api/content.json
// (written by tools/build.py), so it stays current with the site without redeploying.
//
// Transport: Streamable HTTP at /mcp. Dual-era per the MCP spec: modern clients (2026-07-28,
// per-request _meta, server/discover) are served statelessly; legacy clients (2025-11-25 and
// earlier) get an initialize handshake. No sessions in either case.

const SITE = 'https://shaunjithompson.com/';
const DATA_URL = SITE + 'api/content.json';
const MODERN = '2026-07-28';
const LEGACY = ['2025-11-25', '2025-06-18', '2025-03-26'];
const SERVER_INFO = {
  name: 'shaunjithompson',
  title: 'Shaun Ji-Thompson',
  version: '1.0.0',
  description: 'Photo essays from overland journeys and scores for wind band, from shaunjithompson.com.',
  websiteUrl: SITE,
};
const INSTRUCTIONS =
  'Read-only access to shaunjithompson.com: photo essays from overland journeys (2015 onward) and ' +
  'compositions for wind band. Every result includes the page URL on the site. Photos are © Shaun Ji-Thompson.';

const READ = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false };
const TOOLS = [
  {
    name: 'whats_new',
    title: 'What’s new',
    description: 'The most recently published photo essays and scores on shaunjithompson.com, newest first.',
    inputSchema: { type: 'object', properties: { limit: { type: 'integer', minimum: 1, maximum: 20, default: 5, description: 'How many items (default 5).' } } },
    annotations: { title: 'What’s new', ...READ },
  },
  {
    name: 'list_journeys',
    title: 'List journeys',
    description: 'All published photo essays: country, route, when travelled, when published, summary and link.',
    inputSchema: { type: 'object', properties: {} },
    annotations: { title: 'List journeys', ...READ },
  },
  {
    name: 'get_journey',
    title: 'Get journey',
    description: 'One photo essay by country (e.g. "Iran"): its stops in order, captions, dates and photo links.',
    inputSchema: { type: 'object', properties: { country: { type: 'string', description: 'Country name or essay id, e.g. "Georgia" or "georgia-2015".' } }, required: ['country'] },
    annotations: { title: 'Get journey', ...READ },
  },
  {
    name: 'show_photo',
    title: 'Show photo',
    description: 'Shows one photo from an essay as an image, with its caption, place and date. Takes a photo url from get_journey.',
    inputSchema: { type: 'object', properties: { url: { type: 'string', description: 'A photo "url" as returned by get_journey.' } }, required: ['url'] },
    annotations: { title: 'Show photo', ...READ },
  },
  {
    name: 'list_works',
    title: 'List works',
    description: 'All published compositions: title, year, forces, duration, the places they relate to, and links.',
    inputSchema: { type: 'object', properties: {} },
    annotations: { title: 'List works', ...READ },
  },
  {
    name: 'get_work',
    title: 'Get work',
    description: 'One composition by title or id: programme note, instrumentation, premiere, grade, price where set, and links.',
    inputSchema: { type: 'object', properties: { title: { type: 'string', description: 'Work title or id, e.g. "Darial" or "O Mar Novo".' } }, required: ['title'] },
    annotations: { title: 'Get work', ...READ },
  },
];

// ---------- data ----------
async function loadData() {
  const r = await fetch(DATA_URL, { cf: { cacheTtl: 300, cacheEverything: true } });
  if (!r.ok) throw new Error(`Couldn’t load the site’s content (HTTP ${r.status}).`);
  return r.json();
}

const norm = (s) => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();

function findJourney(d, q) {
  const n = norm(q);
  return d.journeys.find((j) => norm(j.id) === n || norm(j.country) === n)
      || d.journeys.find((j) => norm(j.title).includes(n) || j.stops.some((s) => norm(s.place) === n));
}

function findWork(d, q) {
  const n = norm(q);
  return d.works.find((w) => norm(w.id) === n || norm(w.title) === n)
      || d.works.find((w) => norm(w.title).includes(n));
}

const brief = (j) => ({ country: j.country, title: j.title, travelled: j.travelled, published: j.published, route: j.leg, summary: j.summary, url: j.url, score: j.score });
const workBrief = (w) => ({ title: w.title, year: w.year, forces: w.forces, duration: w.duration, about: w.about, places: w.places, url: w.url });

// ---------- tools ----------
const text = (obj) => ({ content: [{ type: 'text', text: typeof obj === 'string' ? obj : JSON.stringify(obj, null, 1) }] });
const fail = (msg) => ({ content: [{ type: 'text', text: msg }], isError: true });

async function callTool(name, args = {}) {
  const d = await loadData();
  switch (name) {
    case 'whats_new': {
      const limit = Math.min(Math.max(parseInt(args.limit ?? 5, 10) || 5, 1), 20);
      const items = [
        ...d.journeys.map((j) => ({ type: 'Photo essay', date: j.published, title: j.title, summary: j.summary, url: j.url })),
        ...d.works.map((w) => ({ type: 'Score', date: w.published || `${w.year}-01-01`, title: w.title, summary: w.about, url: w.url })),
      ].sort((a, b) => String(b.date).localeCompare(String(a.date))).slice(0, limit);
      return text({ items, feed: d.feed });
    }
    case 'list_journeys':
      return text([...d.journeys].sort((a, b) => b.published.localeCompare(a.published)).map(brief));
    case 'get_journey': {
      if (!args.country) return fail('Give a country, e.g. "Iran". Available: ' + d.journeys.map((j) => j.country).join(', ') + '.');
      const j = findJourney(d, args.country);
      if (!j) return fail(`No essay for “${args.country}”. Available: ${d.journeys.map((x) => x.country).join(', ')}.`);
      return text({ ...brief(j), stops: j.stops.map((s) => ({ place: s.place, nativeName: s.nativeName, date: s.date, caption: s.caption,
        photos: s.photos.map((ph) => ({ url: ph.url, alt: ph.alt, date: ph.date })) })) });
    }
    case 'show_photo': {
      let hit;
      for (const j of d.journeys) for (const s of j.stops) for (const ph of s.photos) if (ph.url === args.url) hit = { j, s, ph };
      if (!hit) return fail('That photo isn’t in any published essay. Use a photo url from get_journey.');
      const r = await fetch(hit.ph.small, { cf: { cacheTtl: 86400, cacheEverything: true } });
      if (!r.ok) return fail(`Couldn’t load the photo (HTTP ${r.status}). It’s on the site at ${hit.j.url}`);
      const bytes = new Uint8Array(await r.arrayBuffer());
      let bin = '';
      for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
      return { content: [
        { type: 'image', data: btoa(bin), mimeType: 'image/webp' },
        { type: 'text', text: JSON.stringify({ description: hit.ph.alt, place: hit.s.place, country: hit.j.country, date: hit.ph.date || hit.s.date,
          caption: hit.s.caption, essay: hit.j.url, fullSize: hit.ph.url, credit: '© Shaun Ji-Thompson' }, null, 1) },
      ] };
    }
    case 'list_works':
      return text(d.works.map(workBrief));
    case 'get_work': {
      if (!args.title) return fail('Give a title, e.g. "O Mar Novo". Available: ' + d.works.map((w) => w.title).join('; ') + '.');
      const w = findWork(d, args.title);
      if (!w) return fail(`No work matching “${args.title}”. Available: ${d.works.map((x) => x.title).join('; ')}.`);
      return text(w);
    }
    default:
      return null;
  }
}

// ---------- protocol ----------
const CORS = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'POST, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type, Accept, Authorization, MCP-Protocol-Version, Mcp-Method, Mcp-Name, Mcp-Session-Id',
  'Access-Control-Expose-Headers': 'MCP-Protocol-Version',
};
const json = (status, body, extra = {}) => new Response(body === undefined ? null : JSON.stringify(body),
  { status, headers: { ...(body === undefined ? {} : { 'Content-Type': 'application/json' }), ...CORS, ...extra } });
const rpcErr = (id, code, message, data) => ({ jsonrpc: '2.0', id, error: { code, message, ...(data ? { data } : {}) } });
const decodeHeader = (v) => { const m = /^=\?base64\?(.*)\?=$/.exec(v || ''); return m ? new TextDecoder().decode(Uint8Array.from(atob(m[1]), (c) => c.charCodeAt(0))) : v; };

async function handleRpc(req) {
  let msg;
  try { msg = await req.json(); } catch { return json(400, rpcErr(null, -32700, 'Parse error: the body must be one JSON-RPC message.')); }
  if (!msg || Array.isArray(msg) || typeof msg !== 'object') return json(400, rpcErr(null, -32600, 'Invalid request: send one JSON-RPC message.'));
  if (msg.id === undefined || msg.id === null) return json(202); // notification

  const id = msg.id, params = msg.params || {};
  const version = params._meta?.['io.modelcontextprotocol/protocolVersion'];
  const modern = !!version;

  if (modern) {
    if (version !== MODERN) return json(400, rpcErr(id, -32022, 'Unsupported protocol version', { supported: [MODERN, ...LEGACY], requested: version }));
    const hMethod = req.headers.get('Mcp-Method');
    const hName = req.headers.get('Mcp-Name');
    const bodyName = params.name ?? params.uri;
    if ((hMethod && hMethod !== msg.method) || (hName && decodeHeader(hName) !== bodyName)) return json(400, rpcErr(id, -32020, 'Header mismatch: Mcp-Method / Mcp-Name must match the request body.'));
  }

  const done = (result, extra = {}) => json(200, { jsonrpc: '2.0', id,
    result: modern ? { resultType: 'complete', ...result, ...extra, _meta: { 'io.modelcontextprotocol/serverInfo': SERVER_INFO } } : result });

  switch (msg.method) {
    case 'initialize': {
      const asked = params.protocolVersion;
      return done({ protocolVersion: LEGACY.includes(asked) ? asked : LEGACY[0], capabilities: { tools: { listChanged: false } },
        serverInfo: SERVER_INFO, instructions: INSTRUCTIONS });
    }
    case 'server/discover':
      return done({ supportedVersions: [MODERN, ...LEGACY], capabilities: { tools: {} }, instructions: INSTRUCTIONS }, { ttlMs: 3600000, cacheScope: 'public' });
    case 'ping':
      return done({});
    case 'tools/list':
      return done({ tools: TOOLS }, modern ? { ttlMs: 300000, cacheScope: 'public' } : {});
    case 'tools/call': {
      try {
        const out = await callTool(params.name, params.arguments || {});
        if (!out) return json(200, rpcErr(id, -32602, `Unknown tool “${params.name}”. Tools: ${TOOLS.map((t) => t.name).join(', ')}.`));
        return done(out);
      } catch (e) {
        return done(fail(e.message || 'Something went wrong reading the site.'));
      }
    }
    case 'resources/list': return done({ resources: [] }, modern ? { ttlMs: 300000, cacheScope: 'public' } : {});
    case 'prompts/list': return done({ prompts: [] }, modern ? { ttlMs: 300000, cacheScope: 'public' } : {});
    default:
      return json(modern ? 404 : 200, rpcErr(id, -32601, `Method not found: ${msg.method}`));
  }
}

const ADD_LINK = 'https://claude.ai/customize/connectors?modal=add-custom-connector&connectorName=' +
  encodeURIComponent('Shaun Ji-Thompson') + '&connectorUrl=' + encodeURIComponent('https://mcp.shaunjithompson.com/mcp');

function homePage() {
  return new Response(`<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Shaun Ji-Thompson · Claude connector</title><meta name="robots" content="noindex">
<style>body{margin:0;background:#0C0D0F;color:#F4ECDD;font:16px/1.6 'Inter Tight',system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;padding:24px;box-sizing:border-box}
main{max-width:560px}h1{font:300 40px/1.1 Newsreader,Georgia,serif;margin:0 0 12px}p{color:#A4A8AD;margin:0 0 20px}a{color:#A8B060}
code{display:block;background:#15171A;border:1px solid #23262A;border-radius:6px;padding:12px 14px;color:#F4ECDD;margin:0 0 24px;overflow-wrap:anywhere}</style></head>
<body><main><h1>Claude connector</h1><p>Photo essays and scores from shaunjithompson.com, for Claude and other AI apps. Read-only, no sign-in.</p>
<code>https://mcp.shaunjithompson.com/mcp</code><p><a href="${ADD_LINK}">Add to Claude</a> · <a href="${SITE}follow.html">Other ways to follow</a> · <a href="${SITE}">Back to the site</a></p></main></body></html>`,
  { headers: { 'Content-Type': 'text/html; charset=utf-8' } });
}

export default {
  async fetch(req) {
    const url = new URL(req.url);
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS });
    if (url.pathname === '/mcp' || url.pathname === '/mcp/') {
      if (req.method !== 'POST') return json(405, undefined, { Allow: 'POST' });
      return handleRpc(req);
    }
    if (url.pathname === '/' && req.method === 'GET') return homePage();
    return new Response('Not found', { status: 404, headers: CORS });
  },
};
