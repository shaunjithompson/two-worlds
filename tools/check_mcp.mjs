// Checks the Claude connector (mcp/worker.js) against the built api/content.json, with no network.
//   node tools/check_mcp.mjs        (run after python3 tools/build.py)
import fs from 'node:fs';
import assert from 'node:assert/strict';
import path from 'node:path';
const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..') + '/';
globalThis.fetch = async (u) => {
  const f = ROOT + String(u).replace('https://shaunjithompson.com/', '');
  return fs.existsSync(f) ? new Response(fs.readFileSync(f)) : new Response('missing', { status: 404 });
};
const { default: w } = await import(ROOT + 'mcp/worker.js');
const rpc = async (method, params, headers = {}) => {
  const r = await w.fetch(new Request('https://mcp.shaunjithompson.com/mcp', { method: 'POST',
    headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method, params }) }));
  return [r.status, await r.json()];
};
const M = { _meta: { 'io.modelcontextprotocol/protocolVersion': '2026-07-28' } };

let [s, b] = await rpc('initialize', { protocolVersion: '2025-11-25', capabilities: {}, clientInfo: { name: 'check', version: '1' } });
assert.equal(b.result.protocolVersion, '2025-11-25');
[s, b] = await rpc('server/discover', M);
assert.equal(b.result.resultType, 'complete');
[s, b] = await rpc('tools/list', M);
const tools = b.result.tools;
for (const t of tools) assert.ok(t.annotations?.readOnlyHint && t.annotations?.title && t.name.length <= 64, t.name);
for (const t of tools) {
  const args = { get_journey: { country: 'Iran' }, get_work: { title: 'Darial' } }[t.name] || {};
  [s, b] = await rpc('tools/call', { name: t.name, arguments: args });
  if (t.name === 'show_photo') continue;
  assert.ok(!b.result.isError, `${t.name}: ${b.result.content?.[0]?.text}`);
}
const d = JSON.parse(fs.readFileSync(ROOT + 'api/content.json'));
let n = 0;
for (const j of d.journeys) for (const st of j.stops) for (const ph of st.photos) {
  [s, b] = await rpc('tools/call', { name: 'show_photo', arguments: { url: ph.url } });
  assert.ok(!b.result.isError, `show_photo ${ph.url}: ${b.result.content[0].text}`);
  assert.ok(JSON.stringify(b.result).length < 140000, `show_photo ${ph.url}: result too large for Claude`);
  n++;
}
const strings = (v) => typeof v === 'string' ? [v] : Array.isArray(v) ? v.flatMap(strings) : v && typeof v === 'object' ? Object.values(v).flatMap(strings) : [];
for (const t of strings(d)) assert.ok(!/\[[^\]]*\]/.test(t), `api/content.json has a placeholder: ${t}`);
console.log(`connector ok: ${tools.length} tools, ${n} photos`);
