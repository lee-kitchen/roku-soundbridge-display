const $ = id => document.getElementById(id);
const q = s => document.querySelector(s);
let volume = null;
let before = 30;                  // volume to go back to after mute

async function call(url, body) {
  const r = await fetch(url, body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || 'That did not work (' + r.status + ').');
  return data;
}

const say = text => { $('rcr-msg').textContent = text || ''; };

async function act(action, value) {
  try {
    await call('/api/do', { action, value });
    say();
    setTimeout(refresh, 400);
  } catch (e) { say(e.message); }
}

// text too long for the little screen slides to its end and back
let scrolling = null;
function showPlaying(text) {
  const np = $('np');
  if (np.textContent === text) return;       // leave the movement running
  np.textContent = text;
  np.parentNode.title = text;
  if (scrolling) scrolling.cancel();
  const over = np.offsetWidth - (np.parentNode.clientWidth - 18);
  scrolling = over > 0 ? np.animate(
    [{ transform: 'translateX(0)' }, { transform: 'translateX(0)', offset: 0.15 },
     { transform: `translateX(${-over}px)`, offset: 0.85 }, { transform: `translateX(${-over}px)` }],
    { duration: 3000 + over * 40, iterations: Infinity, direction: 'alternate' }) : null;
}

async function refresh() {
  try {
    const n = await call('/api/now');
    const off = n.power === 'standby';
    showPlaying(off ? 'In standby' : [n.title, n.title !== n.station && n.station].filter(Boolean).join(' · ') || 'Nothing playing');
    q('[data-k="CK_POWER"]').classList.toggle('off', off);
    volume = n.volume;
    $('rcr-vol').textContent = volume === null ? 'vol' : 'vol ' + volume;
    $('rcr-sleep').classList.toggle('on', n.sleep > 0);
    q('#rcr-sleep .sl-t').textContent = n.sleep > 0 ? n.sleep + ' min' : 'sleep';
  } catch (e) { say(e.message); }
}

async function list(title, url, action, label, value = x => x.index) {
  $('rcr-form').hidden = action !== 'station';
  $('rcr-lt').textContent = title;
  $('rcr-items').replaceChildren();
  $('rcr-list').hidden = false;
  const note = text => { const p = document.createElement('p'); p.className = 'none'; p.textContent = text; $('rcr-items').replaceChildren(p); };
  note(action === 'station' ? 'Searching…' : 'Reading from the SoundBridge…');
  try {
    const items = await call(url);
    if (!items.length) return note('Nothing there.');
    $('rcr-items').replaceChildren(...items.map(x => {
      const b = document.createElement('button');
      const n = document.createElement('small');
      const s = document.createElement('span');
      b.type = 'button';
      n.textContent = label(x);
      s.textContent = x.name;          // names come from the unit: never innerHTML
      b.append(n, s);
      b.onclick = () => { $('rcr-list').hidden = true; act(action, value(x)); };
      return b;
    }));
  } catch (e) { note(e.message); }
}

// the volume keys set the level directly, which works whatever is on the display
function step(d) {
  if (volume === null) return;
  volume = Math.max(0, Math.min(100, volume + d));
  $('rcr-vol').textContent = 'vol ' + volume;
  act('volume', volume);
}
document.querySelectorAll('[data-k]').forEach(b => {
  const k = b.dataset.k;
  b.onclick = k === 'CK_VOLUME_UP' ? () => step(5) : k === 'CK_VOLUME_DOWN' ? () => step(-5) : () => act('key', k);
});
// the arrow keys are drawn shapes: let the keyboard press them too
document.querySelectorAll('.pk').forEach(g => g.addEventListener('keydown', e => {
  if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); g.dispatchEvent(new MouseEvent('click')); }
}));
$('rcr-mute').onclick = () => {
  if (volume > 0) before = volume;
  volume = volume > 0 ? 0 : before;
  act('volume', volume);
};
$('rcr-radio').onclick = async () => {
  await list('Radio presets', '/api/presets', 'preset', x => x.slot);
  const b = document.createElement('button');
  b.type = 'button';
  b.textContent = '⌕  Find a station online';
  b.onclick = findOnline;
  $('rcr-items').append(b);
};
$('rcr-queue').onclick = () => list('Play queue', '/api/queue', 'queue', x => x.index + 1);
$('rcr-sleep').onclick = async () => {
  try {
    const d = await call('/api/sleep', {});
    say(d.sleep ? 'Sleep timer: ' + d.sleep + ' minutes' : 'Sleep timer off');
    refresh();
  } catch (e) { say(e.message); }
};
function findOnline() {
  $('rcr-lt').textContent = 'Find a station';
  $('rcr-items').replaceChildren();
  $('rcr-form').hidden = false;
  $('rcr-list').hidden = false;
  $('rcr-q').focus();
}
$('rcr-form').onsubmit = e => {
  e.preventDefault();
  const name = $('rcr-q').value.trim();
  if (name) list('Find a station', '/api/search?q=' + encodeURIComponent(name), 'station', x => x.kbps ? x.kbps + 'k' : '♫', x => x.play);
};
$('rcr-lback').onclick = () => { $('rcr-list').hidden = true; };

// scale to fill the screen, but never so large that it needs scrolling
const fit = () => {
  const r = $('rcremote');
  r.style.zoom = 1;
  r.style.zoom = Math.max(Math.min((innerWidth - 16) / 290, (innerHeight - 16) / r.offsetHeight, 1.6), 0.75);
};
addEventListener('resize', fit);
fit();
refresh();
setInterval(() => { if (!document.hidden) refresh(); }, 5000);
