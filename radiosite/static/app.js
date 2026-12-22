'use strict';
const $ = id => document.getElementById(id);
const audio = $('audio');
let offset = 0;
let request = 0;     // only the newest search may draw

function el(tag, text, cls) {
  const e = document.createElement(tag);
  if (text) e.textContent = text;      // station data is untrusted: never innerHTML
  if (cls) e.className = cls;
  return e;
}

async function getJson(url) {
  const r = await fetch(url);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || 'Something went wrong');
  return data;
}

function row(s) {
  const li = el('li');
  const play = el('button', '▶', 'play');
  play.type = 'button';
  play.setAttribute('aria-label', 'Play ' + s.name);
  play.onclick = () => start(s);
  const info = el('div', '', 'info');
  const logo = el('span', '', 'logo');
  const img = el('img');
  const plain = '/static/radio.svg';          // for stations with no logo, or a broken one
  img.alt = '';
  img.loading = 'lazy';
  img.onerror = () => { img.onerror = null; img.src = plain; };
  img.src = s.icon || plain;
  logo.append(img);
  info.append(el('strong', s.name));
  if (s.direct) {
    const tag = el('span', 'Plays direct', 'direct');
    tag.title = 'The SoundBridge can play this stream itself, without the relay';
    info.append(tag);
  }
  const bits = [s.country, s.tags.join(', '), s.codec, s.bitrate ? s.bitrate + 'k' : ''];
  info.append(el('small', bits.filter(Boolean).join(' · ')));
  li.append(play, logo, info, el('span', s.votes ? '★ ' + s.votes : '', 'votes'));
  if (mine) li.append(mineButtons(s));
  return li;
}

function start(s) {
  document.querySelector('.player').hidden = false;
  $('now').textContent = s.name;
  $('state').textContent = 'Connecting…';
  audio.src = s.url;
  audio.play().catch(() => {});        // failures arrive as the 'error' event
  if (s.id) fetch('/api/played/' + encodeURIComponent(s.id), { method: 'POST' }).catch(() => {});
}

audio.addEventListener('playing', () => { $('state').textContent = 'Playing'; });
audio.addEventListener('pause', () => { if (!audio.error) $('state').textContent = 'Paused'; });
audio.addEventListener('error', () => { $('state').textContent = 'This browser cannot play this station.'; });

async function load(append) {
  const mine = ++request;
  if (!append) { offset = 0; $('list').replaceChildren(); }
  $('status').textContent = 'Loading…';
  $('more').hidden = true;
  const p = new URLSearchParams({ offset });
  for (const k of ['q', 'genre', 'country', 'language']) if ($(k).value) p.set(k, $(k).value);
  const searching = p.size > 1;
  if ($('direct').checked) p.set('direct', '1');
  try {
    const data = await getJson('/api/stations?' + p);
    if (mine !== request) return;
    offset = data.next;
    $('list').append(...data.stations.map(row));
    $('more').hidden = !data.more;
    $('status').textContent = $('list').children.length ? '' : 'No stations match.';
  } catch (e) {
    if (mine !== request) return;
    $('status').textContent = e.message;
    $('more').hidden = !append;
  }
  $('heading').textContent = searching ? 'Matching stations' : 'Top stations';
}

async function fill(id, kind) {
  try {
    for (const x of await getJson('/api/lists/' + kind)) {
      $(id).add(new Option(`${x.label} (${x.count})`, x.value));
    }
  } catch { /* the list stays at "Any" */ }
}

// ---- my radio: presets and favourites (only when the server is set up for one) ----
const SLOTS = [...'ABC'].flatMap(b => [1, 2, 3, 4, 5, 6].map(n => b + n));
let mine = null;
let bank = 'A';

async function send(method, url, body) {
  const r = await fetch(url, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || 'Something went wrong');
  return data;
}

async function change(method, url, body) {
  $('mineStatus').textContent = 'Saving…';
  try {
    mine = await send(method, url, body);
    drawMine();
  } catch (e) {
    $('mineStatus').textContent = e.message;
  }
}

function mineButtons(s) {
  const box = el('span', '', 'actions');
  const fav = el('button', '♥', 'small');
  fav.type = 'button';
  fav.title = 'Add to favourites';
  fav.setAttribute('aria-label', 'Add ' + s.name + ' to favourites');
  fav.onclick = () => change('POST', '/api/radio/favourites', s);
  const pick = el('select', '', 'small');
  pick.setAttribute('aria-label', 'Save ' + s.name + ' to a preset');
  pick.add(new Option('Preset…', ''));
  for (const slot of SLOTS) pick.add(new Option(slot, slot));
  pick.onchange = () => {
    const slot = pick.value;
    pick.value = '';
    const old = mine.presets.find(p => p.slot === slot);
    if (!slot || (old && !confirm(`Replace ${slot} "${old.name}" with "${s.name}"?`))) return;
    change('PUT', '/api/radio/presets/' + slot, { name: s.name, url: s.url });
  };
  const cast = el('button', 'On radio', 'small');
  cast.type = 'button';
  cast.title = 'Play on my radio';
  cast.onclick = () => control('station', { url: s.url });
  box.append(cast, fav, pick);
  return box;
}

function drawMine() {
  $('mine').hidden = false;
  $('mineStatus').textContent = '';
  $('banks').replaceChildren(...[...'ABC'].map(b => {
    const t = el('button', b, b === bank ? 'small on' : 'small');
    t.type = 'button';
    t.onclick = () => { bank = b; drawMine(); };
    return t;
  }));
  $('presets').replaceChildren(...SLOTS.filter(x => x[0] === bank).map(slot => {
    const p = mine.presets.find(x => x.slot === slot);
    const li = el('li');
    if (!p) { li.textContent = '(empty)'; return li; }
    const go = el('button', p.name, 'link');
    go.type = 'button';
    go.onclick = () => control('preset', { value: slot });
    li.append(go);
    return li;
  }));
  $('favs').replaceChildren(...mine.favourites.map(f => {
    const li = el('li');
    const del = el('button', '✕', 'small');
    del.type = 'button';
    del.setAttribute('aria-label', 'Remove ' + f.name);
    del.onclick = () => change('DELETE', '/api/radio/favourites/' + encodeURIComponent(f.id));
    const name = el('div', f.name);
    li.append(name, del);
    return li;
  }));
}

let playing = false;
let polling = false;

async function showNow() {
  if (!mine || polling || document.hidden) return;
  polling = true;
  try {
    const n = await getJson('/api/radio/now');
    const off = n.power !== 'on';
    playing = n.transport === 'Play' && !off;
    $('track').textContent = off ? 'Radio in standby' : n.title || n.station || 'Nothing playing';
    $('station').textContent = off || !n.title ? '\u00a0' : n.station;
    $('toggle').textContent = playing ? 'Pause' : 'Play';
    if (n.volume !== null && document.activeElement !== $('volume')) $('volume').value = n.volume;
  } catch (e) {
    $('track').textContent = e.message;
    $('station').textContent = '\u00a0';
  }
  polling = false;
}

async function control(action, extra) {
  $('mineStatus').textContent = 'Sending…';
  try {
    await send('POST', '/api/radio/control', { action, ...extra });
    $('mineStatus').textContent = '';
    setTimeout(showNow, 1500);
  } catch (e) {
    $('mineStatus').textContent = e.message;
  }
}

$('toggle').addEventListener('click', () => control(playing ? 'pause' : 'play'));
$('volume').addEventListener('change', () => control('volume', { value: Number($('volume').value) }));

async function loadMine() {
  try {
    const data = await getJson('/api/radio');
    if (!data.enabled) return false;
    mine = data;
    drawMine();
    return true;
  } catch (e) {
    $('mine').hidden = false;
    $('mineStatus').textContent = e.message;
    return false;
  }
}

$('search').addEventListener('submit', e => { e.preventDefault(); load(false); });
for (const id of ['genre', 'country', 'language', 'direct']) $(id).addEventListener('change', () => load(false));
$('more').addEventListener('click', () => load(true));
fill('genre', 'genres');
fill('country', 'countries');
fill('language', 'languages');
loadMine().then(() => { load(false); showNow(); });
setInterval(showNow, 5000);
