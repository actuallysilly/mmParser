/*
  Mockfloww panel — the control layer's window, docked against Mockfloww's right edge.
  It never draws chats; it drives them. mockfloww.pyw pushes onSelect(msg) when a
  message is clicked in the chat and onChat(conv) when a fan is opened.
  Also onSource(src) when the source changes and onRun(state) while bots run.
  Built: the real source, grading, bot vs bot (step 5). Forks (step 6) and summaries /
  batches (step 7) are in the approved design and switched off until built.
*/
{
  var API = null, SEL = null, STARS = 0, SRC = "fans", CONV = null, RUN = {}, OPTS = null;
  var SRCNOTE = {
    real: "Your recorded chats, read-only. Pick a fan on the left; click any message to grade it.",
    bots: "An AI fan against her AI, from an opener. Type in the chat as either side whenever you want to step in."
  };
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

  function isBots() { return SRC === "bots"; }

  function fill(sel, items, value) {
    sel.innerHTML = "";
    items.forEach(function (it) {
      var o = document.createElement("option");
      o.value = it.id; o.textContent = it.label; sel.appendChild(o);
    });
    if (value !== undefined && items.some(function (it) { return it.id === value; })) sel.value = value;
  }

  function loadOptions() {
    API.bot_options().then(function (o) {
      OPTS = o;
      fill($("fanbot"), o.fans, "regular");
      fill($("herbot"), o.hers);
      var models = [{ id: "", label: "Default (" + (o.default_model || "?") + ")" }].concat(
        o.models.map(function (m) { return { id: m, label: m }; }));
      fill($("mdl"), models, "");
      $("botnote").textContent = o.models_error ? "Model server: " + o.models_error : "";
    });
  }

  function paintSource() {
    var bots = isBots();
    Array.prototype.forEach.call(document.querySelectorAll("#src button"), function (b) {
      b.setAttribute("aria-pressed", (b.dataset.s === "bots") === bots && b.dataset.s !== "fork");
    });
    $("srcnote").textContent = SRCNOTE[bots ? "bots" : "real"];
    $("bots").classList.toggle("hidden", !bots);
    $("forksec").classList.toggle("hidden", bots);
    if (bots && !OPTS) loadOptions();
    paintRun();
  }

  function paintRun() {
    var bots = isBots(), open = bots && !!CONV, running = !!RUN.running;
    $("step").disabled = !open || running || !!RUN.busy;
    $("run").disabled = !open || running || !!RUN.busy;
    $("stop").disabled = !running;
    $("botset").disabled = $("botdel").disabled = !open || running;
    $("runnote").textContent = !bots ? "Real chats don't run; Step and Run light up for Bot vs bot and Fork."
      : running ? "Running · " + (RUN.turns || 0) + " so far" + (RUN.busy ? " · " + (RUN.busy === "fan" ? "he" : "she") + " is writing" : "")
      : RUN.busy ? (RUN.busy === "fan" ? "He" : "She") + " is writing…"
      : (RUN.error || RUN.status) ? (RUN.error || RUN.status)
      : open ? "Step = one message from whoever's turn it is. Run = until Stop or 40 messages."
      : "Start a new chat, or pick one on the left.";
  }

  window.onSource = function (s) { SRC = s; CONV = null; paintSource(); };
  window.onRun = function (r) { RUN = r || {}; paintRun(); };

  window.onChat = function (c) {
    CONV = c ? c.conv_id : null;
    if (c && c.picks && OPTS) {
      fill($("fanbot"), OPTS.fans, c.picks.fan);
      fill($("herbot"), OPTS.hers, c.picks.her);
      $("mdl").value = c.picks.model || "";
    }
    paintRun();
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

  $("src").addEventListener("click", function (e) {
    var s = e.target.dataset && e.target.dataset.s;
    if (!s || e.target.disabled) return;
    API.source(s === "bots" ? "bots" : "real").then(function (src) { window.onSource(src); });
  });

  function picked() { return [$("fanbot").value, $("herbot").value, $("mdl").value]; }
  function say(id, text) { var b = $(id), was = b.textContent; b.textContent = text; setTimeout(function () { b.textContent = was; }, 1800); }

  $("botnew").addEventListener("click", function () {
    var p = picked();
    API.bot_new(p[0], p[1], p[2]).then(function (r) { if (!r.ok) say("botnew", r.error); });
  });
  $("botset").addEventListener("click", function () {
    var p = picked();
    API.bot_set(p[0], p[1], p[2]).then(function (r) { say("botset", r.ok ? "Applied" : r.error); });
  });
  $("botdel").addEventListener("click", function () {
    if (!window.confirm("Delete this bot chat and every grade in it?")) return;
    API.bot_delete();
  });
  $("step").addEventListener("click", function () {
    API.bot_step().then(function (r) { if (!r.ok) { RUN = { status: r.error }; paintRun(); } });
  });
  $("run").addEventListener("click", function () {
    API.bot_run().then(function (r) { if (!r.ok) { RUN = { status: r.error }; paintRun(); } });
  });
  $("stop").addEventListener("click", function () { API.bot_stop(); });

  // While bots run, the run state also comes by polling (a push can be missed).
  setInterval(function () { if (API && isBots()) API.run_state().then(window.onRun); }, 1500);

  function boot() {
    if (API) return;
    API = window.pywebview.api;
    API.panel_state().then(function (s) {
      $("endpoint").textContent = s.endpoint;
      SRC = s.source; CONV = s.conv_id; RUN = s.run || {};
      paintSource();
      if (s.selected) window.onSelect(s.selected);
    });
  }
  window.addEventListener("pywebviewready", boot);
  if (window.pywebview && window.pywebview.api) boot();
  paintStars();
}
