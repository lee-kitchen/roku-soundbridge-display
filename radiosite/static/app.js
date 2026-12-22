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
  const info = el('div');
  info.append(el('strong', s.name));
  const bits = [s.country, s.tags.join(', '), s.codec, s.bitrate ? s.bitrate + 'k' : ''];
  info.append(el('small', bits.filter(Boolean).join(' · ')));
  li.append(play, info, el('span', s.votes ? '★ ' + s.votes : '', 'votes'));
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
  $('heading').textContent = p.size > 1 ? 'Matching stations' : 'Top stations';
}

async function fill(id, kind) {
  try {
    for (const x of await getJson('/api/lists/' + kind)) {
      $(id).add(new Option(`${x.label} (${x.count})`, x.value));
    }
  } catch { /* the list stays at "Any" */ }
}

$('search').addEventListener('submit', e => { e.preventDefault(); load(false); });
for (const id of ['genre', 'country', 'language']) $(id).addEventListener('change', () => load(false));
$('more').addEventListener('click', () => load(true));
fill('genre', 'genres');
fill('country', 'countries');
fill('language', 'languages');
load(false);
