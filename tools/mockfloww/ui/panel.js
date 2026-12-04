/*
  Mockfloww panel — the control layer's window, docked against Mockfloww's right edge.
  It never draws chats; it drives them. mockfloww.pyw pushes onSelect(msg) when a
  message is clicked in the chat and onChat(conv) when a fan is opened.
  Step 3: the real source and grading. Bot vs bot (step 5), forks (step 6) and
  summaries / batches (step 7) are in the approved design and switched off until built.
*/
{
  var API = null, SEL = null, STARS = 0;
  var WORDS = ["", "harmful or obviously a bot", "wrong move", "sendable after edits", "good, would send", "perfect"];
  var $ = function (id) { return document.getElementById(id); };

  function paintStars() {
    Array.prototype.forEach.call(document.querySelectorAll("#stars button"), function (b) {
      b.classList.toggle("on", +b.dataset.n <= STARS);
      b.setAttribute("aria-checked", +b.dataset.n === STARS);
    });
    $("starword").textContent = STARS ? STARS + " · " + WORDS[STARS]
      : "Pick stars: 1 harmful or bot · 2 wrong move · 3 sendable after edits · 4 good · 5 perfect";
  }

  window.onSelect = function (m) {
    SEL = m;
    $("selnone").classList.toggle("hidden", !!m);
    $("selbox").classList.toggle("hidden", !m);
    if (!m) return;
    var c = $("selorigin");
    c.textContent = m.origin === "human_edited" ? "edited" : m.origin;
    c.className = "chip " + m.origin;
    $("selwho").textContent = (m.who === "fan" ? "fan" : "her") + (m.time ? " · " + m.time : "") +
      (m.model ? " · " + m.model : "") + (m.prompt ? " · " + m.prompt : "");
    $("seltext").textContent = m.text || "[media]";
    STARS = m.stars || 0;
    $("note").value = m.note || "";
    $("rewrite").value = "";
    paintStars();
  };

  window.onChat = function (c) {
    window.onSelect(null);
    var f = c && c.forks || [];
    $("forks").innerHTML = "";
    if (!f.length) { var li = document.createElement("li"); li.textContent = "None yet."; $("forks").appendChild(li); }
  };

  $("stars").addEventListener("click", function (e) {
    var n = +e.target.dataset.n;
    if (n) { STARS = STARS === n ? 0 : n; paintStars(); }
  });

  $("save").addEventListener("click", function () {
    if (!SEL) return;
    var b = this, note = $("note").value.trim(), rw = $("rewrite").value.trim();
    if (!STARS && !note && !rw) { b.textContent = "Stars, a note or a rewrite first"; setTimeout(function () { b.textContent = "Save grade"; }, 1500); return; }
    API.grade(SEL.id, STARS || null, note, rw).then(function (r) {
      b.textContent = r.ok ? "Saved" + (STARS ? " ★" + STARS : "") : "Not saved: " + r.error;
      setTimeout(function () { b.textContent = "Save grade"; }, 1500);
    });
  });

  function boot() {
    if (API) return;
    API = window.pywebview.api;
    API.panel_state().then(function (s) {
      $("endpoint").textContent = s.endpoint;
      if (s.selected) window.onSelect(s.selected);
    });
  }
  window.addEventListener("pywebviewready", boot);
  if (window.pywebview && window.pywebview.api) boot();
  paintStars();
}
