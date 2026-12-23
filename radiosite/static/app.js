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
  const votes = el('span', s.votes ? '★ ' + s.votes : '', 'votes');
  votes.title = 'Listener votes on radio-browser.info';
  li.append(play, logo, info, votes);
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

let shown = [];                               // the stations loaded so far, with their rows

// Names are put in order here as well, so that "Top stations" can be read A to Z without becoming the whole directory's A to Z.
function arrange() {
  const rows = $('sort').value === 'name'
    ? [...shown].sort((a, b) => a.s.name.trim().localeCompare(b.s.name.trim(), undefined, { sensitivity: 'base', numeric: true }))
    : shown;
  $('list').append(...rows.map(x => x.li));
  const words = $('filter').value.toLowerCase().split(/\s+/).filter(Boolean);
  let count = 0;
  for (const { s, li } of shown) {
    const text = [s.name, s.country, s.tags.join(' '), s.codec, s.direct ? 'plays direct' : ''].join(' ').toLowerCase();
    li.hidden = !words.every(w => text.includes(w));
    if (!li.hidden) count++;
  }
  $('status').textContent = !shown.length ? 'No stations match.' : words.length ? `Showing ${count} of ${shown.length} loaded stations.` : '';
}

async function load(append) {
  const mine = ++request;
  if (!append) { offset = 0; shown = []; $('list').replaceChildren(); }
  $('status').textContent = 'Loading…';
  $('more').hidden = true;
  const p = new URLSearchParams({ offset });
  for (const k of ['q', 'genre', 'country', 'language']) if ($(k).value) p.set(k, $(k).value);
  const searching = p.size > 1;
  // A to Z of the whole directory is no use to anyone, so without a search the most played are fetched and then ordered
  if ($('sort').value && (searching || $('sort').value !== 'name')) p.set('sort', $('sort').value);
  if ($('direct').checked) p.set('direct', '1');
  try {
    const data = await getJson('/api/stations?' + p);
    if (mine !== request) return;
    offset = data.next;
    shown.push(...data.stations.map(s => ({ s, li: row(s) })));
    $('more').hidden = !data.more;
    arrange();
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
let radio = '';                                 // MAC address of the radio chosen in this browser
try { radio = localStorage.getItem('radio') || ''; } catch { /* private window: not remembered */ }
let known = [];

const forRadio = url => url + '?radio=' + encodeURIComponent(radio);
const modelName = r => r.model ? 'SoundBridge ' + r.model : 'SoundBridge';

function drawRadios() {
  $('mine').hidden = false;
  $('radioPick').replaceChildren(...known.map(r => new Option(`${r.name} (${r.model || '?'})${r.online ? '' : ' - not found'}`, r.id, false, r.id === radio)));
  const r = known.find(x => x.id === radio);
  $('infoTitle').textContent = r ? r.name : 'About this radio';
  const rows = !r ? [] : [['Model', modelName(r)], ['Unit name', r.unit], ['Address', r.ip], ['MAC', r.mac], ['Software', r.software],
    ['Status', r.online ? 'Connected' : 'Not answering']];
  $('radioInfo').replaceChildren(...rows.filter(x => x[1]).flatMap(([k, v]) => [el('span', k), el('span', v)]));
  if (!r) $('radioInfo').textContent = 'No radios yet. Open "Manage devices" to find them.';
  if ($('radioList').contains(document.activeElement) && document.activeElement.tagName === 'INPUT') return;
  $('radioList').replaceChildren(...known.map(x => {
    const li = el('li');
    const name = el('input');
    name.value = x.name;
    name.maxLength = 32;
    name.setAttribute('aria-label', 'Name of the radio at ' + x.ip);
    name.onchange = () => changeRadios({ action: 'rename', mac: x.id, name: name.value });
    li.append(name, el('span', `${x.model || '?'} · ${x.ip}`));
    if (known.length > 1) {
      const del = el('button', '✕', 'small');
      del.type = 'button';
      del.setAttribute('aria-label', 'Remove ' + x.name);
      del.onclick = () => { if (confirm(`Remove "${x.name}" from the list?`)) changeRadios({ action: 'remove', mac: x.id }); };
      li.append(del);
    }
    return li;
  }));
}

async function choose(mac) {
  radio = mac;
  try { localStorage.setItem('radio', mac); } catch { /* not remembered */ }
  mine = null;
  drawRadios();
  drawBanks();                                  // a saved bank stays on screen
  $('track').textContent = $('station').textContent = '\u00a0';
  $('mineStatus').textContent = mac ? 'Loading…' : '';
  if (!mac) return;
  try {
    const data = await getJson(forRadio('/api/radio'));
    if (radio !== mac) return;                  // another radio was chosen meanwhile
    mine = data;
    drawMine();
    showNow();
  } catch (e) {
    if (radio === mac) $('mineStatus').textContent = e.message;
  }
}

async function takeRadios(data) {
  known = data.radios;
  if (known.some(r => r.id === radio)) drawRadios();
  else await choose(known[0] ? known[0].id : '');
}

async function changeRadios(body) {
  $('radioMsg').textContent = body.action === 'scan' ? 'Looking for radios…' : 'Working…';
  $('scan').disabled = true;
  try {
    const data = await send('POST', '/api/radios', body);
    $('radioMsg').textContent = body.action === 'scan' ? `${data.found} found.` : '';
    await takeRadios(data);
    return true;
  } catch (e) {
    $('radioMsg').textContent = e.message;
    return false;
  } finally {
    $('scan').disabled = false;
  }
}

async function send(method, url, body) {
  const r = await fetch(url, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || 'Something went wrong');
  return data;
}

async function change(method, url, body) {
  $('mineStatus').textContent = 'Saving…';
  try {
    mine = await send(method, forRadio(url), body);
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
    const bk = theBank();
    const old = (bk || mine).presets.find(p => p.slot === slot);
    if (!slot || (old && !confirm(`Replace ${slot} "${old.name}" with "${s.name}"${bk ? ` in the bank "${bk.name}"` : ''}?`))) return;
    if (bk) changeBank({ action: 'set', id: bk.id, slot, name: s.name, url: s.url, direct: s.direct }, `Saved to ${slot} of "${bk.name}".`);
    else change('PUT', '/api/radio/presets/' + slot, { name: s.name, url: s.url });
  };
  const cast = el('button', 'On radio', 'small ico cast');
  cast.type = 'button';
  cast.title = 'Play on my radio';
  cast.onclick = () => control('station', { url: s.url });
  box.append(cast, fav, pick);
  return box;
}

// Also used while the chosen radio is not answering (mine is null): a saved bank is shown all the same.
function drawMine() {
  $('mine').hidden = false;
  if (mine) $('mineStatus').textContent = '';
  $('banks').replaceChildren(...[...'ABC'].map(b => {
    const t = el('button', b, b === bank ? 'small on' : 'small');
    t.type = 'button';
    t.onclick = () => { bank = b; drawMine(); };
    return t;
  }));
  const saved = theBank();
  const source = saved || mine;
  $('presets').replaceChildren(...(source ? SLOTS.filter(x => x[0] === bank) : []).map(slot => {
    const p = source.presets.find(x => x.slot === slot);
    const li = el('li');
    if (!p) { li.textContent = '(empty)'; return li; }
    if (saved) {                                  // a saved bank is not on the radio, so there is nothing to play
      li.append(el('span', p.name + ' '));
      const del = el('button', '✕', 'small');
      del.type = 'button';
      del.setAttribute('aria-label', `Remove ${p.name} from the bank`);
      del.onclick = () => changeBank({ action: 'set', id: saved.id, slot, url: '' }, `Removed from "${saved.name}".`);
      li.append(del);
      return li;
    }
    const go = el('button', p.name, 'link');
    go.type = 'button';
    go.onclick = () => control('preset', { value: slot });
    li.append(go);
    return li;
  }));
  if (!source) {
    const r = known.find(x => x.id === radio);
    $('presets').replaceChildren(el('li', `${r ? r.name : 'The radio'} is not answering, so its presets cannot be read. Choose a saved bank, or another radio.`));
  }
  $('favs').replaceChildren(...(mine ? mine.favourites : []).map(f => {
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

// ---- preset banks: all 18 presets under a name ----
let bankData = { banks: [], writable: false };
let bankBusy = false;
const GENRE_PICKS = ['60s', '70s', '80s', '90s', 'blues', 'chillout', 'classic rock', 'classical', 'country', 'dance', 'electronic', 'folk', 'hits', 'indie', 'jazz', 'news', 'oldies', 'pop', 'reggae', 'rock', 'soul', 'talk'];

const theBank = () => bankData.banks.find(b => b.id === $('bankPick').value);

function drawBanks(selected) {
  const now = selected === undefined ? $('bankPick').value : selected;
  const current = known.find(r => r.id === radio);
  $('bankPick').replaceChildren(new Option(current ? `Presets on ${current.name} now` : 'Presets on the radio now', ''),
    ...bankData.banks.map(b => new Option(`Bank: ${b.name} (${b.presets.length})`, b.id, false, b.id === now)));
  const bk = theBank();
  const lock = bankBusy || !bankData.writable;
  $('bankLoad').hidden = $('bankRename').hidden = $('bankDelete').hidden = !bk;
  $('bankKeep').hidden = !!bk;
  $('bankNew').disabled = $('bankRename').disabled = $('bankDelete').disabled = lock;
  $('bankPick').disabled = $('radioPick').disabled = bankBusy;
  $('bankLoad').disabled = bankBusy || !mine;
  $('bankKeep').disabled = lock || !mine;
  $('fillGo').disabled = bankBusy || (bk ? !bankData.writable : !mine);
  $('fillGo').textContent = bk ? `Fill the bank "${bk.name}"` : 'Fill the radio';
  drawMine();
}

async function loadBanks() {
  try {
    bankData = await getJson('/api/banks');
    drawBanks();
    if (!bankData.writable) $('bankMsg').textContent = 'Roku UI is not running: banks can be loaded but not changed.';
  } catch (e) {
    $('bankMsg').textContent = e.message;
  }
}

async function changeBank(body, done) {
  $('bankMsg').textContent = body.action === 'fill' ? 'Finding stations…' : 'Saving…';
  bankBusy = true;
  drawBanks();
  let ok = false;
  try {
    bankData = await send('POST', forRadio('/api/banks'), body);
    $('bankMsg').textContent = done || '';
    ok = true;
  } catch (e) {
    $('bankMsg').textContent = e.message;
  }
  bankBusy = false;
  drawBanks();
  return ok;
}

async function newBank(action) {
  const name = (prompt('Name for the new bank') || '').trim();
  if (!name) return;
  if (await changeBank({ action, name }, `Saved the bank "${name}".`)) {
    const made = bankData.banks.find(b => b.name === name);
    if (made) drawBanks(made.id);
  }
}

async function loadBank() {
  const bk = theBank();
  if (!bk || !mine) return;
  $('bankMsg').textContent = 'Comparing…';
  bankBusy = true;
  drawBanks();
  try {
    const { slots } = await getJson(forRadio(`/api/banks/${encodeURIComponent(bk.id)}/changes`));
    if (!slots.length) {
      $('bankMsg').textContent = 'The radio already has exactly this bank.';
    } else if (confirm(`Put the bank "${bk.name}" on the radio? ${slots.length} preset(s) will be rewritten (${slots.join(', ')}). This takes about ${Math.ceil(slots.length * 2.6)} seconds.`)) {
      for (const [n, slot] of slots.entries()) {
        $('bankMsg').textContent = `Writing ${slot} (${n + 1} of ${slots.length})…`;
        await send('POST', forRadio(`/api/banks/${encodeURIComponent(bk.id)}/load/${slot}`));
      }
      mine = await getJson(forRadio('/api/radio'));
      $('bankPick').value = '';
      $('bankMsg').textContent = `Loaded "${bk.name}".`;
    } else {
      $('bankMsg').textContent = '';
    }
  } catch (e) {
    $('bankMsg').textContent = e.message;
  }
  bankBusy = false;
  drawBanks();
}

async function fillEmpty() {
  const bk = theBank();
  const body = { genres: [...$('genrePicks').querySelectorAll('input:checked')].map(c => c.value), direct: $('fillDirect').checked, country: $('country').value };
  if (bk) { await changeBank({ action: 'fill', id: bk.id, ...body }, `Filled "${bk.name}". Press "Load to radio" to use it.`); return; }
  if (!mine) return;
  const empty = SLOTS.filter(x => !mine.presets.some(p => p.slot === x));
  if (!empty.length) { $('bankMsg').textContent = 'There are no empty presets to fill.'; return; }
  if (!confirm(`Fill ${empty.length} empty preset(s) on the radio (${empty.join(', ')}) with random stations?`)) return;
  bankBusy = true;
  drawBanks();
  try {
    for (const [n, slot] of empty.entries()) {
      $('bankMsg').textContent = `Filling ${slot} (${n + 1} of ${empty.length})…`;
      mine = await send('POST', forRadio('/api/radio/fill/' + slot), body);
      drawMine();
    }
    $('bankMsg').textContent = 'Done.';
  } catch (e) {
    $('bankMsg').textContent = e.message;
  }
  bankBusy = false;
  drawBanks();
}

$('genrePicks').replaceChildren(...GENRE_PICKS.map(g => {
  const l = el('label', '', 'check');
  const c = el('input');
  c.type = 'checkbox';
  c.value = g;
  l.append(c, g);
  return l;
}));
function bankMenu(open) {
  $('bankTools').hidden = !open;
  $('bankMenu').setAttribute('aria-expanded', String(open));
}
$('bankMenu').addEventListener('click', () => bankMenu($('bankTools').hidden));
$('bankTools').addEventListener('click', () => bankMenu(false));                   // a choice was made
document.addEventListener('click', e => { if (!e.target.closest('#bankMenu, #bankTools')) bankMenu(false); });
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && !$('bankTools').hidden) { bankMenu(false); $('bankMenu').focus(); }
});
$('bankPick').addEventListener('change', () => {
  $('bankMsg').textContent = '';
  if (!theBank() && !mine && radio) choose(radio);        // try the radio again
  else drawBanks();
});
$('bankNew').addEventListener('click', () => newBank('new'));
$('bankKeep').addEventListener('click', () => newBank('keep'));
$('bankLoad').addEventListener('click', loadBank);
$('fillGo').addEventListener('click', fillEmpty);
$('bankRename').addEventListener('click', () => {
  const bk = theBank();
  const name = bk && (prompt('New name for the bank', bk.name) || '').trim();
  if (name && name !== bk.name) changeBank({ action: 'rename', id: bk.id, name }, 'Renamed.');
});
$('bankDelete').addEventListener('click', () => {
  const bk = theBank();
  if (bk && confirm(`Delete the bank "${bk.name}"? The presets on the radio are not changed.`)) changeBank({ action: 'delete', id: bk.id }, 'Deleted.');
});

let playing = false;
let polling = false;

async function showNow() {
  if (!mine || polling || document.hidden) return;
  polling = true;
  const asked = radio;
  try {
    const n = await getJson(forRadio('/api/radio/now'));
    if (asked !== radio) { polling = false; return; }
    const off = n.power !== 'on';
    playing = n.transport === 'Play' && !off;
    $('track').textContent = off ? 'Radio in standby' : n.title || n.station || 'Nothing playing';
    $('station').textContent = off || !n.title ? '\u00a0' : n.station;
    $('toggle').textContent = playing ? 'Pause' : 'Play';
    $('toggle').classList.toggle('pausing', playing);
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
    await send('POST', forRadio('/api/radio/control'), { action, ...extra });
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
    const data = await getJson('/api/radios');
    if (data.enabled) { await takeRadios(data); await loadBanks(); }
  } catch (e) {
    $('mine').hidden = false;
    $('mineStatus').textContent = e.message;
  }
}

// names and devices changed in Roku UI, or in another window, show up here
setInterval(async () => {
  if (!mine && radio && !bankBusy && !document.hidden && known.some(r => r.id === radio && r.online)) await choose(radio);
  if (!known.length || document.hidden || $('radioPick') === document.activeElement) return;
  try {
    const data = await getJson('/api/radios');
    if (data.enabled) await takeRadios(data);
    if (data.enabled && !bankBusy) await loadBanks();
  } catch { /* try again next time */ }
}, 30000);

$('radioPick').addEventListener('change', () => choose($('radioPick').value));
$('infoBtn').addEventListener('click', () => $('infoBox').showModal());
$('infoBox').addEventListener('click', e => { if (e.target === $('infoBox')) $('infoBox').close(); });      // a click outside the box
$('scan').addEventListener('click', () => changeRadios({ action: 'scan' }));
$('addRadio').addEventListener('submit', async e => {
  e.preventDefault();
  if (await changeRadios({ action: 'add', ip: $('addIp').value })) $('addIp').value = '';
});

$('search').addEventListener('submit', e => { e.preventDefault(); load(false); });
for (const id of ['genre', 'country', 'language', 'direct']) $(id).addEventListener('change', () => load(false));
$('more').addEventListener('click', () => load(true));
$('sort').addEventListener('change', () => load(false));
$('filter').addEventListener('input', arrange);
fill('genre', 'genres');
fill('country', 'countries');
fill('language', 'languages');
loadMine().then(() => load(false));
setInterval(showNow, 5000);
