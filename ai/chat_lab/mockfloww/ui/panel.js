/*
  Mockfloww panel — the control layer's window, docked against Mockfloww's right edge.
  It never draws chats; it drives them. mockfloww.pyw pushes onSelect(msg) when a
  message is clicked in the chat and onChat(info) when a chat is opened (its bots, its
  forks, its pair); onSource(src) when the source changes; onRun(state) while bots run.
  Built: the real source, grading, bot vs bot (step 5), forks (step 6). Summaries and
  batches (step 7) are in the approved design and switched off until built.
*/
{
  var API = null, SEL = null, STARS = 0, SRC = "fans", CONV = null, RUN = {}, OPTS = null, INFO = null;
  var EDITING = false;
  var SRCNOTE = {
    real: "Your recorded chats, read-only. Pick a fan on the left. Click any message, then Fork here to let the AI take over from it.",
    bots: "An AI fan against her AI, from an opener. Type in the chat as either side whenever you want to step in.",
    fork: "The real chat up to the message you picked, then the AI. Graded forks are kept; the rest go when Mockfloww closes."
  };
  var WORDS = ["", "harmful or obviously a bot", "wrong move", "sendable after edits", "good, would send", "perfect"];
  var $ = function (id) { return document.getElementById(id); };

  function kind() { return SRC === "bots" ? "bots" : SRC === "fork" ? "fork" : "real"; }
  function runnable() { return kind() !== "real"; }

  function paintStars() {
    Array.prototype.forEach.call(document.querySelectorAll("#stars button"), function (b) {
      b.classList.toggle("on", +b.dataset.n <= STARS);
      b.setAttribute("aria-checked", +b.dataset.n === STARS);
    });
    $("starword").textContent = STARS ? STARS + " · " + WORDS[STARS]
      : "Pick stars: 1 harmful or bot · 2 wrong move · 3 sendable after edits · 4 good · 5 perfect";
  }

  function stopEditing() {
    EDITING = false;
    $("seltext").contentEditable = "false";
    $("edit").textContent = "Edit message";
  }

  window.onSelect = function (m) {
    SEL = m;
    stopEditing();
    $("selnone").classList.toggle("hidden", !!m);
    $("selbox").classList.toggle("hidden", !m);
    paintRun();
    if (!m) return;
    var c = $("selorigin");
    c.textContent = m.origin === "human_edited" ? "edited" : m.origin;
    c.className = "chip " + m.origin;
    $("selwho").textContent = (m.who === "fan" ? "fan" : "her") + (m.time ? " · " + m.time : "") +
      (m.model ? " · " + m.model : "") + (m.prompt ? " · " + m.prompt : "");
    $("seltext").textContent = m.text || "[media]";
    // Recorded chats are kept as read: fork them, or grade with a rewrite.
    $("edit").disabled = !runnable();
    STARS = m.stars || 0;
    $("note").value = m.note || "";
    $("rewrite").value = "";
    paintStars();
  };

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
      if (INFO && INFO.picks) setPicks(INFO.picks);
    });
  }

  function setPicks(p) {
    if (!OPTS || !p) return;
    fill($("fanbot"), OPTS.fans, p.fan);
    fill($("herbot"), OPTS.hers, p.her);
    $("mdl").value = p.model || "";
  }

  function paintSource() {
    var k = kind();
    Array.prototype.forEach.call(document.querySelectorAll("#src button"), function (b) {
      b.setAttribute("aria-pressed", b.dataset.s === k);
    });
    $("srcnote").textContent = SRCNOTE[k];
    // The pickers drive bot chats and forks; on a real chat they are what Fork here uses.
    $("bots").classList.toggle("hidden", k === "real" && !(SEL && CONV));
    $("botnew").classList.toggle("hidden", k !== "bots");
    $("pairsec").classList.toggle("hidden", k !== "fork");
    $("forksec").classList.toggle("hidden", k === "bots");
    $("forkhere").classList.toggle("hidden", k !== "real");
    if (!OPTS) loadOptions();
    paintRun();
  }

  function paintRun() {
    var k = kind(), open = runnable() && !!CONV, running = !!RUN.running;
    $("step").disabled = !open || running || !!RUN.busy;
    $("run").disabled = !open || running || !!RUN.busy;
    $("stop").disabled = !running;
    $("forkhere").disabled = !(k === "real" && SEL && CONV);
    $("botset").disabled = $("botdel").disabled = !open || running;
    $("bots").classList.toggle("hidden", k === "real" && !(SEL && CONV));
    $("runnote").textContent = k === "real"
      ? (SEL && CONV ? "Fork here: this chat up to the message you clicked, then the bots picked above."
        : "Real chats don't run; Step and Run light up for Bot vs bot and Fork.")
      : running ? "Running · " + (RUN.turns || 0) + " so far" + (RUN.busy ? " · " + (RUN.busy === "fan" ? "he" : "she") + " is writing" : "")
      : RUN.busy ? (RUN.busy === "fan" ? "He" : "She") + " is writing…"
      : (RUN.error || RUN.status) ? (RUN.error || RUN.status)
      : open ? "Step = one message from whoever's turn it is. Run = until Stop or 40 messages."
      : k === "fork" ? "Open a fork on the left, or make one: Real chat, click a message, Fork here."
      : "Start a new chat, or pick one on the left.";
  }

  function paintPair(p) {
    $("pairnone").classList.toggle("hidden", !!p);
    $("pairbox").classList.toggle("hidden", !p);
    if (!p) return;
    $("pairreal").textContent = p.real_text;
    $("pairai").textContent = p.ai_text;
    Array.prototype.forEach.call(document.querySelectorAll("#pair div"), function (d) {
      d.classList.toggle("win2", d.dataset.c === p.chosen);
    });
  }

  function paintForks(list) {
    var ul = $("forks");
    ul.innerHTML = "";
    if (!list || !list.length) {
      var none = document.createElement("li"); none.textContent = "None yet."; ul.appendChild(none);
      return;
    }
    list.forEach(function (f) {
      var li = document.createElement("li"), a = document.createElement("span"), b = document.createElement("span");
      a.textContent = "at #" + f.at + " · " + f.model;
      if (f.stars) { b.textContent = "★".repeat(f.stars) + " kept"; b.style.color = "var(--gold)"; }
      else if (f.chosen) b.textContent = "picked: " + f.chosen + " better · kept";
      else b.textContent = f.kept ? "kept" : "not graded: goes on close";
      li.appendChild(a); li.appendChild(b);
      li.className = "link" + (f.open ? " open" : "");
      li.title = "Open this fork";
      li.addEventListener("click", function () { API.open_fork(f.id); });
      ul.appendChild(li);
    });
  }

  // Refresh what the panel shows about the open chat, without touching your selection.
  function paintChat(c) {
    var fresh = !c || !INFO || c.conv_id !== INFO.conv_id;
    INFO = c;
    CONV = c ? c.conv_id : null;
    if (c && fresh) setPicks(c.picks);
    paintPair(c && c.pair);
    paintForks(c && c.forks);
    paintRun();
  }

  window.onSource = function (s) { SRC = s; CONV = null; INFO = null; window.onSelect(null); paintSource(); paintChat(null); };
  window.onRun = function (r) { RUN = r || {}; paintRun(); };
  window.onChat = function (c) {
    var fresh = !c || !INFO || c.conv_id !== INFO.conv_id;
    paintChat(c);
    if (fresh) window.onSelect(null);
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

  // Edit message: the quote becomes editable; the second click saves it.
  $("edit").addEventListener("click", function () {
    if (!SEL) return;
    if (!EDITING) {
      EDITING = true;
      $("seltext").contentEditable = "true";
      $("seltext").focus();
      this.textContent = "Save edit";
      return;
    }
    var text = $("seltext").innerText.trim();
    API.edit(SEL.id, text).then(function (r) {
      if (!r.ok) { say("edit", r.error); return; }
      stopEditing();
    });
  });

  $("pairbox").addEventListener("click", function (e) {
    var which = e.target.dataset && e.target.dataset.pick;
    if (!which) return;
    API.pair_choose(which).then(function (r) { if (!r.ok) say(e.target.id || "pairbox", r.error); });
  });

  $("src").addEventListener("click", function (e) {
    var s = e.target.dataset && e.target.dataset.s;
    if (!s || e.target.disabled) return;
    API.source(s === "real" ? "real" : s).then(function (src) { window.onSource(src); });
  });

  function picked() { return [$("fanbot").value, $("herbot").value, $("mdl").value]; }
  function say(id, text) {
    var b = $(id); if (!b) return;
    var was = b.textContent; b.textContent = text; setTimeout(function () { b.textContent = was; }, 2200);
  }

  $("forkhere").addEventListener("click", function () {
    var p = picked();
    API.fork_here(p[0], p[1], p[2]).then(function (r) { if (!r.ok) say("forkhere", r.error); });
  });
  $("botnew").addEventListener("click", function () {
    var p = picked();
    API.bot_new(p[0], p[1], p[2]).then(function (r) { if (!r.ok) say("botnew", r.error); });
  });
  $("botset").addEventListener("click", function () {
    var p = picked();
    API.bot_set(p[0], p[1], p[2]).then(function (r) { say("botset", r.ok ? "Applied" : r.error); });
  });
  $("botdel").addEventListener("click", function () {
    if (!window.confirm("Delete this chat and every grade in it?")) return;
    API.bot_delete();
  });
  $("step").addEventListener("click", function () {
    API.bot_step().then(function (r) { if (!r.ok) { RUN = { status: r.error }; paintRun(); } });
  });
  $("run").addEventListener("click", function () {
    API.bot_run().then(function (r) { if (!r.ok) { RUN = { status: r.error }; paintRun(); } });
  });
  $("stop").addEventListener("click", function () { API.bot_stop(); });

  // While bots run, the run state (and a fork's pair) also come by polling: a push can be missed.
  setInterval(function () {
    if (!API || !runnable()) return;
    API.run_state().then(window.onRun);
    if (SRC === "fork" && CONV) API.chat_info().then(function (c) { if (c) paintChat(c); });
  }, 1500);

  function boot() {
    if (API) return;
    API = window.pywebview.api;
    API.panel_state().then(function (s) {
      $("endpoint").textContent = s.endpoint;
      SRC = s.source; CONV = s.conv_id; RUN = s.run || {};
      paintSource();
      if (s.selected) window.onSelect(s.selected);
      if (CONV) API.chat_info().then(function (c) { if (c) paintChat(c); });
    });
  }
  window.addEventListener("pywebviewready", boot);
  if (window.pywebview && window.pywebview.api) boot();
  paintStars();
}
