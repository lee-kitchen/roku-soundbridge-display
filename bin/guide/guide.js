/* The guide's menu, built from this list so every page stays small. To add a page: add a line here and make the .html file. */
(function () {
  var PAGES = [
    ['Start', [['index', 'Guide home'], ['apps', 'The three apps'], ['getting-started', 'Getting started'], ['folders', 'Folders and files'], ['main-menu', 'The main menu']]],
    ['Screens', [['message', 'Message'], ['clock', 'Clock'], ['now-playing', 'Now playing'], ['weather', 'Weather'], ['headlines', 'Headlines'], ['trains', 'Trains'], ['flights', 'Flights'], ['countdown', 'Countdown'], ['sprites', 'Sprites'], ['custom-screens', 'Custom screens'], ['playlists', 'Screen playlists']]],
    ['Control', [['remote-control', 'Remote control'], ['roku-remote', 'Roku Remote'], ['radio-guide', 'Radio Guide'], ['synology-setup', 'NAS: Radio Guide'], ['synology-roku-ui', 'NAS: Roku UI'], ['radio-presets', 'Radio presets'], ['music-server', 'Music server'], ['lyrion', 'Lyrion']]],
    ['Set up', [['my-devices', 'My Devices'], ['roku-settings', 'Roku settings and backup'], ['connections', 'Connections'], ['demo', 'Demo']]],
    ['The unit', [['soundbridge-models', 'The SoundBridge models'], ['firmware', 'Firmware'], ['compared-with-original', 'Compared with the original'], ['troubleshooting', 'Troubleshooting']]]
  ];
  var flat = []; PAGES.forEach(function (g) { g[1].forEach(function (p) { flat.push(p); }); });
  var cur = (location.pathname.split('/').pop() || 'index.html').replace(/\.html$/, '') || 'index';
  var top = document.createElement('div'); top.id = 'g-top';
  top.innerHTML = '<button id="g-menu" type="button">Menu</button><b>Roku SoundBridge display: user guide</b><a class="app" href="../" title="Back to the app">Open the app</a>';
  var wrap = document.createElement('div'); wrap.id = 'g-wrap';
  var nav = document.createElement('nav'); nav.id = 'g-nav';
  PAGES.forEach(function (g) {
    var h = document.createElement('h4'); h.textContent = g[0]; nav.appendChild(h);
    g[1].forEach(function (p) { var a = document.createElement('a'); a.href = p[0] + '.html'; a.textContent = p[1]; if (p[0] === cur) a.className = 'on'; nav.appendChild(a); });
  });
  var main = document.querySelector('main');
  document.body.insertBefore(top, document.body.firstChild);
  main.parentNode.insertBefore(wrap, main); wrap.appendChild(nav); wrap.appendChild(main);
  top.querySelector('#g-menu').onclick = function () { nav.classList.toggle('open'); };
  var i = flat.findIndex(function (p) { return p[0] === cur; });
  if (i >= 0) {
    var pn = document.createElement('div'); pn.className = 'pn';
    pn.innerHTML = (i > 0 ? '<a href="' + flat[i - 1][0] + '.html">&larr; ' + flat[i - 1][1] + '</a>' : '<span></span>') + (i < flat.length - 1 ? '<a href="' + flat[i + 1][0] + '.html">' + flat[i + 1][1] + ' &rarr;</a>' : '<span></span>');
    main.appendChild(pn);
  }
})();
