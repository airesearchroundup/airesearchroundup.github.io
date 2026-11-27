// Search page: filter the episode index (search.json) by all typed words.
(function () {
  var q = document.getElementById('q'), out = document.getElementById('results');
  if (!q || !out) return;
  var idx = null, base = out.dataset.base;
  fetch(base.replace(/episodes\/$/, '') + 'search.json').then(function (r) { return r.json(); }).then(function (d) { idx = d; run(); });
  function run() {
    if (!idx) return;
    var words = q.value.toLowerCase().split(/\s+/).filter(Boolean);
    out.replaceChildren();
    if (!words.length) return;
    var hits = idx.filter(function (e) { var t = e[1].toLowerCase(); return words.every(function (w) { return t.indexOf(w) >= 0; }); }).slice(0, 60);
    hits.forEach(function (e) {
      var li = document.createElement('li'), a = document.createElement('a'), s = document.createElement('span');
      a.href = base + e[0] + '/'; a.textContent = e[1]; s.className = 'muted'; s.textContent = ' ' + e[2];
      li.append(a, s); out.append(li);
    });
    if (!hits.length) { var li = document.createElement('li'); li.textContent = 'No episodes match.'; out.append(li); }
  }
  q.addEventListener('input', run);
})();
