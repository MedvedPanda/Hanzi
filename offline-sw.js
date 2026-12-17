/* Hanzi: only same-origin, immutable, verified offline packs. */
const base = new URL(self.registration.scope);
const url = path => new URL(path, base).href;
const prefix = 'hanzi-offline-v1:' + base.pathname + ':';
const meta = prefix + 'state';
const marker = url('offline-pack-state');
let sync = null;

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));

async function saved() {
  const response = await (await caches.open(meta)).match(marker);
  if (!response) return null;
  const data = await response.json();
  if (!(await caches.has(data.name))) return null;
  return data;
}

function notify(port, data) {
  try { port.postMessage(data); } catch {}
}

self.addEventListener('message', event => {
  const port = event.ports[0];
  if (!port || !['status', 'download', 'update'].includes(event.data?.action)) return;
  const action = event.data.action;
  event.waitUntil((async () => {
    try {
      if (sync) {
        const active = sync;
        active.ports.add(port);
        if (active.last) notify(port, active.last);
        await active.promise;
        return;
      }
      const old = await saved();
      if (sync) {
        const active = sync;
        active.ports.add(port);
        if (active.last) notify(port, active.last);
        await active.promise;
        return;
      }
      if (action === 'status' || (action === 'update' && !old)) {
        notify(port, {type: 'done', pack: old && {version: old.version, bytes: old.bytes}});
        return;
      }
      const run = {ports: new Set([port])};
      sync = run;
      const broadcast = msg => { run.last = msg; run.ports.forEach(p => notify(p, msg)); };
      run.promise = download(old, broadcast).catch(error => {
        broadcast({type: 'error', kept: !!old, message: error?.name === 'QuotaExceededError' ? 'storage' : 'download'});
      }).finally(() => { sync = null; });
      await run.promise;
    } catch {
      notify(port, {type: 'error', kept: false, message: 'storage'});
    }
  })());
});

async function download(old, broadcast) {
  const response = await fetch(url('offline-release.json'), {cache: 'no-store', signal: AbortSignal.timeout(15000)});
  if (!response.ok) throw Error('release');
  const {version, files} = await response.json();
  if (!/^[a-f0-9]{24}$/.test(version) || !Array.isArray(files) || files.length > 1500 ||
      files[0]?.[0] !== 'index.html' || !files.every(([path, hash, size]) =>
        /^(index\.html|offline-glyphs\.json|ARPHICPL\.TXT|audio\/[A-Za-z0-9/_-]+\.mp3)$/.test(path) &&
        /^[a-f0-9]{64}$/.test(hash) && Number.isSafeInteger(size) && size > 0 && size < 5e6)) throw Error('manifest');
  const bytes = files.reduce((total, f) => total + f[2], 0);
  if (bytes > 60e6) throw Error('manifest size');
  if (old?.version === version) {
    const existing = await caches.open(old.name);
    if ((await existing.keys()).length === files.length && await existing.match(url('index.html'))) {
      broadcast({type: 'done', pack: {version, bytes}});
      return;
    }
  }
  const name = prefix + 'pack:' + version + ':' + Date.now().toString(36);
  const staging = await caches.open(name);
  const prior = old && await caches.open(old.name);
  let cursor = 0, completed = 0, problem = null;
  broadcast({type: 'progress', completed, count: files.length, updating: !!old, bytes});
  try {
    async function copyWorker() {
      while (!problem && cursor < files.length) {
        const [path, hash, size] = files[cursor++];
        const key = url(path);
        try {
          let asset = old?.hashes[path] === hash ? await prior.match(key) : null;
          if (!asset) {
            asset = await fetch(key, {cache: 'no-store', signal: AbortSignal.timeout(20000)});
            if (!asset.ok || asset.redirected) throw Error(path);
            const data = await asset.clone().arrayBuffer();
            const digest = [...new Uint8Array(await crypto.subtle.digest('SHA-256', data))]
              .map(b => b.toString(16).padStart(2, '0')).join('');
            if (data.byteLength !== size || digest !== hash) throw Error('hash ' + path);
          }
          await staging.put(key, asset);
          ++completed;
          if (completed % 8 === 0 || completed === files.length) {
            broadcast({type:'progress', completed, count:files.length, updating:!!old, bytes});
          }
        } catch (error) { problem = error; }
      }
    }
    await Promise.all(Array.from({length: 8}, copyWorker));
    if (problem) throw problem;
    const data = {version, name, bytes, hashes: Object.fromEntries(files.map(([path, hash]) => [path, hash]))};
    // Commit only after every fetch succeeds; never evict the previous pack first.
    await (await caches.open(meta)).put(marker, new Response(JSON.stringify(data), {headers:{'Content-Type':'application/json'}}));
    broadcast({type:'done', pack:{version, bytes}, updated: !!old});
  } catch (error) {
    await caches.delete(name).catch(() => {});
    throw error;
  }
  // Removing superseded/cancelled packs must not undo a successful update.
  await Promise.all((await caches.keys()).filter(key => key.startsWith(prefix + 'pack:') && key !== name)
    .map(key => caches.delete(key))).catch(() => {});
}

self.addEventListener('fetch', event => {
  const request = event.request;
  const target = new URL(request.url);
  if (request.method !== 'GET' || target.origin !== base.origin || !target.pathname.startsWith(base.pathname)) return;
  const path = target.pathname.slice(base.pathname.length);
  const nav = request.mode === 'navigate' && ['', 'index.html'].includes(path);
  if (!nav && path !== 'offline-glyphs.json' && path !== 'ARPHICPL.TXT' && !path.startsWith('audio/')) return;
  event.respondWith((async () => {
    let response;
    try {
      const pack = await saved();
      if (pack) response = await (await caches.open(pack.name)).match(url(nav ? 'index.html' : path));
    } catch {}
    if (!response) return fetch(request);
    const range = request.headers.get('Range');
    if (!range || !path.endsWith('.mp3')) return response;
    // Safari starts media playback with Range: bytes=0-1.
    const data = await response.arrayBuffer();
    const len = data.byteLength, match = /^bytes=(\d*)-(\d*)$/.exec(range);
    const start = match && (match[1] ? Number(match[1]) : Math.max(0, len - Number(match[2])));
    const end = match && (match[1] && match[2] ? Math.min(len - 1, Number(match[2])) : len - 1);
    if (!match || (!match[1] && !match[2]) || start >= len || start > end) {
      return new Response(null, {status:416, headers:{'Content-Range':`bytes */${len}`}});
    }
    return new Response(data.slice(start, end + 1), {status:206, headers:{
      'Content-Type': 'audio/mpeg', 'Accept-Ranges':'bytes',
      'Content-Length': String(end - start + 1), 'Content-Range': `bytes ${start}-${end}/${len}`,
    }});
  })());
});
