(() => {
  const $ = (id) => document.getElementById(id);
  const VALUE = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };
  const FULL = { p: 8, n: 2, b: 2, r: 2, q: 1 };
  let state = window.GAME;
  let selected = null;
  let view = null; // null یعنی وضعیت زنده؛ در غیر این صورت شماره‌ی حرکت
  let rewinding = false; // حرکت از یک وضعیت قبلی فرستاده شده
  let hint = null; // پیشنهاد حرکت
  let thinking = false;
  let sound = true;
  let audio;

  const myColor = () => (state.black.id === window.ME ? "b" : "w");
  const name = (sq) => "abcdefgh"[sq % 8] + (8 - Math.floor(sq / 8));
  const colorOf = (p) => (p === p.toUpperCase() ? "w" : "b");
  const shownPly = () => (view === null ? state.moves.length : view);
  const live = () => view === null || view === state.moves.length;

  function fromFen(fen) {
    const out = [];
    for (const ch of fen.split(" ")[0].replaceAll("/", "")) {
      if (ch >= "1" && ch <= "8") for (let i = 0; i < +ch; i++) out.push("");
      else out.push(ch);
    }
    return out;
  }
  const START = fromFen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR");
  const shownBoard = () => (live() ? state.board : view === 0 ? START : fromFen(state.fens[view - 1]));

  function piece(p) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 45 45");
    svg.setAttribute("class", "piece " + (colorOf(p) === "w" ? "white" : "black"));
    const use = document.createElementNS(ns, "use");
    use.setAttribute("href", "#p-" + p.toLowerCase());
    svg.append(use);
    return svg;
  }

  // آیکون Fluent + متن
  function label(el, glyph, text) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("class", "fi");
    const use = document.createElementNS(ns, "use");
    use.setAttribute("href", "#i-" + glyph);
    svg.append(use);
    el.replaceChildren(svg, text ? " " + text : "");
  }

  function beep(freq) {
    if (!sound) return;
    try {
      audio = audio || new AudioContext();
      const osc = audio.createOscillator(), gain = audio.createGain();
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.12, audio.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + 0.12);
      osc.connect(gain).connect(audio.destination);
      osc.start();
      osc.stop(audio.currentTime + 0.12);
    } catch (e) {}
  }

  // قلعه: علاوه بر دو خانه حرکت دادن شاه، می‌توان شاه را روی رخ هم برد
  function castles() {
    const king = myColor() === "w" ? "e1" : "e8";
    const sq = shownBoard().findIndex((p, i) => name(i) === king && p.toLowerCase() === "k");
    if (sq < 0) return [];
    const rank = king[1];
    return [["g", "h", "قلعه‌ی کوچک O-O"], ["c", "a", "قلعه‌ی بزرگ O-O-O"]]
      .map(([to, rook, label]) => ({ from: king, uci: king + to + rank, rook: rook + rank, label }))
      .filter((c) => legalNow().includes(c.uci));
  }

  function targetsFrom(sq) {
    const from = name(sq);
    return legalNow().filter((m) => m.startsWith(from)).map((m) => m.slice(2, 4))
      .concat(castles().filter((c) => c.from === from).map((c) => c.rook));
  }

  function renderCastles() {
    const box = $("castle");
    box.replaceChildren();
    for (const c of canMove() ? castles() : []) {
      const b = document.createElement("button");
      label(b, "chess", c.label);
      b.onclick = () => send(c.uci);
      box.append(b);
    }
  }

  function drawBoard() {
    renderCastles();
    const el = $("board"), board = shownBoard(), ply = shownPly();
    const last = ply ? state.ucis[ply - 1] : null;
    const targets = selected === null ? [] : targetsFrom(selected);
    el.replaceChildren();
    for (let i = 0; i < 64; i++) {
      const sq = myColor() === "w" ? i : 63 - i; // مهره‌های خودی همیشه پایین
      const cell = document.createElement("button");
      cell.type = "button";
      cell.dataset.sq = name(sq);
      cell.setAttribute("aria-label", name(sq) + " " + board[sq]);
      cell.className = "sq " + ((Math.floor(sq / 8) + (sq % 8)) % 2 ? "dark" : "light");
      if (last && [last.slice(0, 2), last.slice(2, 4)].includes(name(sq))) cell.classList.add("last");
      if (sq === selected) cell.classList.add("selected");
      if (targets.includes(name(sq))) cell.classList.add(board[sq] ? "capture" : "target");
      if (i % 8 === 0) cell.dataset.rank = name(sq)[1];
      if (i >= 56) cell.dataset.file = name(sq)[0];
      const p = board[sq];
      if (p) cell.append(piece(p));
      if (hint && hint.ply === ply && [hint.uci.slice(0, 2), hint.uci.slice(2, 4)].includes(name(sq))) cell.classList.add("hint");
      if (live() && state.check && p === (state.turn === "w" ? "K" : "k")) cell.classList.add("check");
      cell.onclick = () => click(sq);
      cell.draggable = !!p && colorOf(p) === myColor();
      cell.ondragstart = (e) => {
        if (!canMove()) return e.preventDefault();
        e.dataTransfer.setData("text", name(sq));
        selected = sq;
        const moves = targetsFrom(sq);
        el.querySelectorAll(".sq").forEach((c) => moves.includes(c.dataset.sq) && c.classList.add("target"));
      };
      cell.ondragover = (e) => e.preventDefault();
      cell.ondrop = (e) => { e.preventDefault(); click(sq); };
      el.append(cell);
    }
  }

  // در بازی با بات می‌توان از وضعیت‌های قبلی هم حرکت کرد
  const canMove = () => state.status === "active" && (live()
    ? state.turn === myColor()
    : state.bot && (view % 2 === 0 ? "w" : "b") === myColor());
  const legalNow = () => (live() ? state.legal : (state.past && state.past[view]) || []);

  function send(uci) {
    selected = null;
    rewinding = !live();
    socket.emit("move", { game_id: state.id, uci, ply: shownPly() });
    state.legal = [];
    state.past = [];
    drawBoard();
  }

  function askPromotion(base) {
    const dialog = $("promotion"), box = dialog.querySelector(".row");
    box.replaceChildren();
    for (const kind of "qrbn") {
      const b = document.createElement("button");
      b.className = "sq light promo";
      b.append(piece(myColor() === "w" ? kind.toUpperCase() : kind));
      b.onclick = () => { dialog.close(); send(base + kind); };
      box.append(b);
    }
    dialog.showModal();
  }

  function click(sq) {
    if (!live() && !state.bot && state.status === "active") {
      go(Infinity); // در بازی دونفره حرکت قبلی پس گرفته نمی‌شود
      return toast("به وضعیت فعلی بازی برگشتید.");
    }
    if (!canMove() || !window.socket) return;
    if (selected !== null) {
      const castle = castles().find((c) => c.from === name(selected) && c.rook === name(sq));
      if (castle) return send(castle.uci);
      const base = name(selected) + name(sq);
      if (legalNow().includes(base)) return send(base);
      if (legalNow().includes(base + "q")) return askPromotion(base);
    }
    const p = shownBoard()[sq];
    selected = p && colorOf(p) === myColor() && sq !== selected ? sq : null;
    drawBoard();
  }

  function playerBar(el, color) {
    const p = color === "w" ? state.white : state.black;
    const board = shownBoard(), enemy = color === "w" ? "b" : "w";
    el.replaceChildren();
    el.classList.toggle("turn", state.status === "active" && state.turn === color);
    const who = document.createElement("span");
    who.className = "grow";
    who.textContent = p.name + (p.rating ? ` (${p.rating})` : "");
    const taken = document.createElement("span");
    taken.className = "taken";
    for (const [kind, full] of Object.entries(FULL)) {
      const left = board.filter((x) => x && x.toLowerCase() === kind && colorOf(x) === enemy).length;
      for (let i = left; i < full; i++) taken.append(piece(enemy === "w" ? kind.toUpperCase() : kind));
    }
    const lead = board.reduce((s, x) => s + (x ? VALUE[x.toLowerCase()] * (colorOf(x) === color ? 1 : -1) : 0), 0);
    if (lead > 0) taken.append(" +" + lead);
    el.append(who, taken);
  }

  function renderMoves() {
    const box = $("moves");
    box.replaceChildren();
    state.moves.forEach((san, i) => {
      if (i % 2 === 0) {
        const n = document.createElement("span");
        n.textContent = i / 2 + 1 + ".";
        box.append(n);
      }
      const b = document.createElement("button");
      b.textContent = san;
      b.className = shownPly() === i + 1 ? "on" : "";
      b.onclick = () => go(i + 1);
      box.append(b);
    });
    const on = box.querySelector(".on");
    if (on) box.scrollTop = on.offsetTop - box.offsetTop - box.clientHeight / 2;
  }

  function go(ply) {
    view = ply >= state.moves.length ? null : Math.max(0, ply);
    selected = null;
    render();
  }

  function result() {
    const winner = state.result === "1-0" ? "w" : state.result === "0-1" ? "b" : null;
    return winner === null ? "بازی مساوی شد" : winner === myColor() ? "شما بردید" : "شما باختید";
  }

  function render() {
    const me = myColor();
    playerBar($("top"), me === "w" ? "b" : "w");
    playerBar($("bottom"), me);

    let text, glyph = "hourglass";
    if (state.status === "waiting") text = "در انتظار پیوستن حریف…";

    else if (state.status === "over") { text = `${result()} — ${state.reason}`; glyph = "flag-f"; }
    else {
      text = state.turn === me ? "نوبت شماست" : state.bot ? "بات در حال فکر کردن…" : "نوبت حریف";
      glyph = state.turn === me ? "checkmark_circle-f" : state.bot ? "bot" : "hourglass";
      if (state.check) text += " (کیش!)";
      if (state.draw_offer_by && state.draw_offer_by !== window.ME) text += " — حریف پیشنهاد تساوی داده";
    }
    if (!live()) text += state.bot && state.status === "active"
      ? " · با حرکت از اینجا، بازی از همین‌جا ادامه می‌یابد" : " · در حال مرور حرکت‌های قبلی";
    if (hint && hint.ply === shownPly()) text += ` · پیشنهاد: \u2066${hint.san}\u2069`;
    label($("status"), glyph, text);
    if ($("hint")) {
      $("hint").hidden = state.status !== "active";
      $("hint").disabled = thinking || !canMove();
      $("hint").querySelector("span").textContent = thinking ? "در حال فکر…" : "راهنما";
    }

    if ($("waiting")) $("waiting").hidden = state.status !== "waiting";
    $("actions").hidden = state.status !== "active";
    const draw = $("draw");
    if (draw) {
      draw.disabled = state.draw_offer_by === window.ME;
      label(draw, "handshake", state.draw_offer_by && state.draw_offer_by !== window.ME ? "قبول تساوی" : "پیشنهاد تساوی");
    }
    renderMoves();
    drawBoard();
  }

  function update(next) {
    if (next.id !== state.id) return;
    const moved = next.moves.length > state.moves.length;
    const ended = next.status === "over" && state.status !== "over";
    const joined = state.status === "waiting" && next.status === "active";
    state = next;
    selected = null;
    hint = null;
    thinking = false;
    if (rewinding || (view !== null && view >= state.moves.length)) view = null;
    rewinding = false;
    // لینک بازی دوباره باید به حریفی که تازه پیوسته اشاره کند
    const opponent = myColor() === "w" ? state.black.id : state.white.id;
    if ($("rematch") && opponent) $("rematch").action = "/challenge/" + opponent;
    render();
    if (moved) beep(state.check ? 880 : 440);
    if (joined) { beep(660); toast("حریف وارد شد. بازی شروع شد!"); }
    if (ended) {
      $("over-title").textContent = result();
      $("over-reason").textContent = state.reason;
      $("over").showModal();
    }
  }

  function addChat({ user, text }) {
    const box = $("chat");
    if (!box) return;
    const row = document.createElement("div");
    row.className = "bubble" + (user === window.MYNAME ? " mine" : "");
    row.textContent = text;
    row.title = user;
    box.append(row);
    box.scrollTop = box.scrollHeight;
  }

  document.querySelectorAll("[data-nav]").forEach((b) => (b.onclick = () => go(
    { first: 0, prev: shownPly() - 1, next: shownPly() + 1, live: Infinity }[b.dataset.nav])));
  $("sound").onclick = () => { sound = !sound; label($("sound"), sound ? "speaker_2" : "speaker_mute"); };
  if ($("copy")) $("copy").onclick = async () => {
    try { await navigator.clipboard.writeText($("copy").dataset.link); toast("لینک کپی شد"); }
    catch (e) { prompt("این لینک را کپی کنید:", $("copy").dataset.link); }
  };
  $("resign").onclick = () => $("confirm").showModal();
  $("confirm").onclose = () => {
    if ($("confirm").returnValue === "yes" && window.socket) socket.emit("resign", { game_id: state.id });
    $("confirm").returnValue = "";
  };

  const say = (text) => window.socket && state.status !== "waiting" && socket.emit("chat", { game_id: state.id, text });
  if ($("chat-form")) {
    $("chat-form").onsubmit = (e) => {
      e.preventDefault();
      const input = $("chat-input");
      if (input.value.trim()) say(input.value);
      input.value = "";
    };
    document.querySelectorAll(".quick button").forEach((b) => (b.onclick = () => say(b.textContent)));
  }

  if (window.socket) {
    const join = () => socket.emit("join_game", { game_id: state.id });
    socket.on("connect", join);
    if (socket.connected) join();
    socket.on("state", update);
    socket.on("chat", addChat);
    socket.on("hint", (h) => {
      if (h.game_id !== state.id) return;
      thinking = false;
      hint = h;
      render();
    });
    socket.on("disconnect", () => { thinking = false; render(); });
    if ($("hint")) $("hint").onclick = () => {
      thinking = true;
      socket.emit("hint", { game_id: state.id, ply: shownPly() });
      render();
    };
    if ($("draw")) $("draw").onclick = () => socket.emit("draw", { game_id: state.id });
  }

  window.CHATS.forEach(addChat);
  render();
})();
