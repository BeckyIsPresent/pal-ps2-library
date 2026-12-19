"use strict";
{
  const COVERS = "https://raw.githubusercontent.com/xlenore/ps2-covers/main/covers/default/";
  const SNAPS = "https://raw.githubusercontent.com/libretro-thumbnails/Sony_-_PlayStation_2/master/Named_Snaps/";
  const PAGE = { grid: 60, list: 20 };
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const fold = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

  const DB = window.GAMES || { games: [] };
  const games = DB.games;
  // Any serial finds its game, so links and saved lists survive a change of main serial.
  const byId = new Map(games.flatMap((g) => g.serials.map((s) => [s, g])));
  for (const g of games) for (const id of [g.id, ...(g.was || [])]) byId.set(id, g);
  for (const g of games) {
    g.hay = fold([g.title, ...(g.aka || []), ...g.serials, g.dev, g.pub].filter(Boolean).join(" "));
    g.own = g.shots.length > 0;
    if (g.snap) g.shots = [SNAPS + encodeURIComponent(g.snap), ...g.shots];
    g.year = g.date ? +g.date.slice(0, 4) : 0;
  }

  // ---- saved lists -------------------------------------------------------
  const KEY = "pal-ps2-lists";
  const LISTS = { own: "Owned", done: "Played" };
  const PICKS = { nostalgia: "Want (Nostalgia)", cool: "Want (Cool)", no: "Don’t Want" }; // one per game
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(KEY)) || {}; } catch { /* storage unavailable or corrupt */ }
  for (const k in { ...LISTS, ...PICKS }) saved[k] = [...new Set((Array.isArray(saved[k]) ? saved[k] : []).map((s) => byId.get(s)?.id || s))];
  // The wishlist was replaced by the Want buttons. Games saved in it stay stored, and can be found with a filter.
  const oldWish = (Array.isArray(saved.wish) ? saved.wish : []).map((s) => byId.get(s)?.id || s);
  const has = (list, id) => saved[list].includes(id);
  const picked = (id) => Object.keys(PICKS).find((k) => has(k, id)) || "";
  function toggle(list, id) {
    const on = has(list, id);
    for (const k of list in PICKS ? Object.keys(PICKS) : [list]) saved[k] = saved[k].filter((x) => x !== id);
    if (!on) saved[list] = [...saved[list], id];
    try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch { /* keep in memory */ }
  }

  // ---- covers: try each serial in turn, the title underneath is the fallback
  const cover = (g, eager) =>
    `<div class="cover"><span aria-hidden="true">${esc(g.title)}</span><img alt="" ${eager ? "" : 'loading="lazy"'} src="${COVERS}${esc(g.serials[0])}.jpg" data-rest="${esc([...g.serials.slice(1, 4), g.cover].filter(Boolean).join(" "))}"></div>`;
  document.addEventListener("error", (e) => {
    const img = e.target;
    if (img.tagName !== "IMG") return;
    const rest = (img.dataset.rest || "").split(" ").filter(Boolean);
    if (rest.length) { img.dataset.rest = rest.slice(1).join(" "); img.src = COVERS + rest[0] + ".jpg"; }
    else if (img.closest(".strip")) img.closest("button").remove();
    else img.remove();
  }, true);

  // ---- filters -----------------------------------------------------------
  const tally = (get) => {
    const m = new Map();
    for (const g of games) for (const v of [get(g)].flat()) if (v) m.set(v, (m.get(v) || 0) + 1);
    return m;
  };
  const options = (id, any, entries) => {
    $(id).innerHTML = `<option value="">${any}</option>` + entries.map(([v, n]) => `<option value="${esc(v)}">${esc(v)}${n ? ` (${n})` : ""}</option>`).join("");
  };
  const alpha = (m) => [...m].sort((a, b) => a[0].localeCompare(b[0]));
  options("genre", "Any", alpha(tally((g) => g.genres)));
  options("pub", "Any", alpha(tally((g) => g.pub)).filter(([, n]) => n > 2));
  const years = [...tally((g) => g.year).keys()].sort();
  options("y0", "Any", years.map((y) => [y])); options("y1", "Any", years.map((y) => [y]));

  const VIEW = "pal-ps2-view";
  const credit = (g) => !g.shots.length ? "" : `<p class="credit">${g.snap
    ? `${g.own ? "First image" : "Image"}: <a href="https://github.com/libretro-thumbnails/Sony_-_PlayStation_2" target="_blank" rel="noopener">libretro thumbnails</a>, matched by title${g.own ? ". " : ""}` : ""}${g.own
    ? `${g.snap ? "Others" : "Screenshots"}: <a href="${esc(g.url)}" target="_blank" rel="noopener">PlayStation DataCenter</a>` : ""}</p>`;
  const score = (g) => g.mc ? `<span class="mc ${g.mc >= 75 ? "good" : g.mc >= 50 ? "mixed" : "poor"}" title="Metacritic score, PS2 version"><span class="sr">Metacritic score </span>${g.mc}</span>` : "";
  // No price data is stored: free sources do not allow it, so link to shops' live prices instead.
  const term = (g) => encodeURIComponent(g.title.replace(/\(.*?\)/g, " ").replace(/[^\p{L}\p{N}'’.&!]+/gu, " ").trim());
  const vinted = (g) => `<a class="vinted" href="https://www.vinted.co.uk/catalog?search_text=${term(g)}%20ps2" target="_blank" rel="noopener" aria-label="Search Vinted for ${esc(g.title)}">VINTED</a>`;
  const prices = (g) => {
    const name = term(g);
    const link = (url, text) => `<a href="${url}" target="_blank" rel="noopener">${text}</a>`;
    return `<p class="prices">Check price: ${link(`https://uk.webuy.com/search?stext=${name}%20playstation%202`, "CeX")} · ${link(`https://www.ebay.co.uk/sch/i.html?_nkw=${name}%20ps2%20pal&LH_Sold=1&LH_Complete=1`, "eBay sold (sign-in needed)")}</p>`;
  };
  let view = "grid";
  try { if (localStorage.getItem(VIEW) === "list") view = "list"; } catch { /* keep grid */ }
  const meta = (g) => esc([g.year || "", g.genres[0]].filter(Boolean).join(" · ") || g.id);
  const card = (g) => `<button class="card" data-id="${g.id}">${cover(g)}<strong>${esc(g.title)}</strong><small>${score(g)}${meta(g)}</small></button>`;
  // Four screenshots for a list row, random on each visit. The site's first few are often the intro video,
  // so skip them when there are enough others. A US image (in English) keeps its place at the front.
  const sample = (g) => {
    if (g.sample) return g.sample;
    const lead = g.snap ? g.shots.slice(0, 1) : [];
    let rest = g.shots.slice(lead.length);
    if (rest.length >= 8) rest = rest.slice(4);
    for (let i = rest.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [rest[i], rest[j]] = [rest[j], rest[i]];
    }
    return (g.sample = [...lead, ...rest].slice(0, 4));
  };
  const row = (g) => `<article class="row">
      <div class="left"><button class="thumb" data-id="${g.id}" tabindex="-1" aria-hidden="true">${cover(g)}</button>
        <div class="picks" role="group" aria-label="Do you want ${esc(g.title)}?">${Object.entries(PICKS).map(([k, n]) => `<button data-toggle="${k}" data-game="${g.id}" aria-pressed="${has(k, g.id)}">${n}</button>`).join("")}</div></div>
      <div><h3><button data-id="${g.id}">${esc(g.title)}</button></h3>
        <p class="meta">${score(g)}${esc([g.year || "", g.genres.join(", "), g.dev, g.playersText].filter(Boolean).join(" · ") || g.id)}</p>
        ${g.desc ? `<p>${esc(g.desc)} <a href="${esc(g.url)}" target="_blank" rel="noopener">Read more</a></p>` : `<p class="meta">No description available.</p>`}
        ${g.shots.length ? `<button class="shots" data-id="${g.id}" tabindex="-1" aria-hidden="true">${sample(g).map((s) => `<img alt="" loading="lazy" src="${esc(s)}">`).join("")}</button>${credit(g)}` : ""}
        ${prices(g)}
        <div class="actions">${vinted(g)}</div>
      </div>
      <p class="note">${esc(g.title)} is hidden. <button data-undo="${g.id}" aria-label="Undo hiding ${esc(g.title)}">Undo</button></p></article>`;

  let list = "", shown = [], drawn = 0;
  const FIELDS = ["genre", "players", "y0", "y1", "pub", "mine", "nous", "full", "showno"];
  const val = (id) => ($(id).type === "checkbox" ? $(id).checked : $(id).value);

  // Don't Want games are left out of the main list, unless asked for. Personal lists always show everything in them.
  const hiding = () => !list && !val("showno") && val("mine") !== "no";
  let hidden = 0;
  const count = () => {
    const n = (x) => x.toLocaleString("en-GB"), left = hiding() ? shown.filter((g) => !has("no", g.id)).length : shown.length;
    $("count").textContent = `${n(left)} ${left === 1 ? "game" : "games"}${hidden ? ` (${n(hidden)} hidden)` : ""}`;
  };

  function apply() {
    const f = Object.fromEntries(FIELDS.map((k) => [k, val(k)]));
    const words = fold($("q").value).split(/\s+/).filter(Boolean);
    shown = games.filter((g) =>
      (!list || has(list, g.id)) &&
      words.every((w) => g.hay.includes(w)) &&
      (!f.genre || g.genres.includes(f.genre)) &&
      (!f.players || (f.players === "1" ? g.players === 1 : g.players >= +f.players)) &&
      (!f.y0 || (g.year && g.year >= +f.y0)) && (!f.y1 || (g.year && g.year <= +f.y1)) &&
      (!f.pub || g.pub === f.pub) &&
      (!f.mine || (f.mine === "wish" ? oldWish.includes(g.id) : f.mine === "none" ? !picked(g.id) : picked(g.id) === f.mine)) &&
      (!f.nous || g.noUS) && (!f.full || g.full));
    const all = shown.length;
    if (hiding()) shown = shown.filter((g) => !has("no", g.id));
    hidden = all - shown.length;
    const sort = $("sort").value;
    const title = (a, b) => a.title.localeCompare(b.title, "en", { numeric: true });
    shown.sort(sort === "title" ? title : sort === "score" ? (a, b) => (b.mc || 0) - (a.mc || 0) || title(a, b) : (a, b) => {
      if (!a.date !== !b.date) return a.date ? -1 : 1;
      const d = (a.date || "").localeCompare(b.date || "");
      return (sort === "new" ? -d : d) || title(a, b);
    });
    count();
    $("random").disabled = !shown.length;
    $("grid").innerHTML = ""; drawn = 0;
    $("grid").className = view;
    for (const b of document.querySelectorAll("[data-view]")) b.setAttribute("aria-pressed", b.dataset.view === view);
    if (!shown.length) {
      $("grid").innerHTML = `<p class="empty">${!games.length ? "No data yet. Run “python crawl.py” to build data/games.js, then reload."
        : list && !saved[list].length ? `Your ${LISTS[list].toLowerCase()} list is empty. Open a game to add it.`
        : hidden ? "Every match is marked Don’t Want. Tick “Show Don’t Want games” to see them."
        : "No games match. Try removing a filter."}</p>`;
    }
    draw(); progress();
  }
  function draw() {
    if (drawn >= shown.length) return;
    $("grid").insertAdjacentHTML("beforeend", shown.slice(drawn, drawn + PAGE[view]).map(view === "list" ? row : card).join(""));
    drawn += PAGE[view];
    progress();
  }

  // ---- progress bar: the last game on screen, out of every game in the current list
  function progress() {
    const items = $("grid").children, bar = $("progress");
    bar.hidden = !shown.length || $("grid").getBoundingClientRect().top > 0;
    if (bar.hidden) return;
    let lo = 0, hi = items.length; // items are in page order, so halve the search each time
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (items[mid].getBoundingClientRect().top < innerHeight - 40) lo = mid + 1; else hi = mid;
    }
    const at = Math.max(1, lo), share = at / shown.length;
    bar.querySelector("i").style.transform = `scaleX(${share})`;
    bar.querySelector("span").textContent = `${at.toLocaleString("en-GB")} of ${shown.length.toLocaleString("en-GB")} (${share < 0.1 ? (share * 100).toFixed(1) : Math.floor(share * 100)}%)`;
  }
  let queued = false;
  const onScroll = () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; progress(); });
  };
  addEventListener("scroll", onScroll, { passive: true });
  addEventListener("resize", onScroll);
  const watcher = new IntersectionObserver((es) => {
    if (!es[0].isIntersecting) return;
    draw(); watcher.unobserve($("more")); watcher.observe($("more")); // re-check: the sentinel may still be in view
  }, { rootMargin: "800px" });

  function counts() {
    for (const b of document.querySelectorAll("#tabs button")) {
      b.setAttribute("aria-pressed", b.dataset.list === list);
      if (b.dataset.list) b.querySelector("b").textContent = saved[b.dataset.list].length || "";
    }
  }

  // ---- game page ---------------------------------------------------------
  const when = (d) => {
    const [y, m, day] = d.split("-").map(Number);
    if (!m) return String(y);
    return new Date(y, m - 1, day || 1).toLocaleDateString("en-GB", { year: "numeric", month: "long", ...(day && { day: "numeric" }) });
  };
  const dlg = $("game");
  function show(id) {
    const g = byId.get(id);
    if (!g) { if (dlg.open) dlg.close(); return; }
    const facts = [
      ["Genre", g.genre], ["Developer", g.dev], ["Publisher", g.pub], ["Released", g.date && when(g.date)],
      ["Players", g.playersText], ["Languages", g.langs.join(", ") || (g.unsure && "Not confirmed, probably English")], ["Features", (g.feats || []).join(", ")],
      ["Serials", g.serials.join(", ")], ["Also listed as", (g.aka || []).join(", ")],
    ].filter(([, v]) => v);
    const shots = g.shots || [];
    dlg.innerHTML = `<div class="sheet"><div class="side">${cover(g, true)}
        <div class="lists">${Object.entries({ nostalgia: PICKS.nostalgia, cool: PICKS.cool, ...LISTS }).map(([k, n]) => `<button data-toggle="${k}" data-game="${g.id}" aria-pressed="${has(k, g.id)}">${n}</button>`).join("")}${vinted(g)}</div></div>
      <div><h2>${esc(g.title)}</h2><button class="close" aria-label="Close">×</button>
        ${shots.length ? `<div class="big"><img alt="Screenshot of ${esc(g.title)}" src="${esc(shots[0])}"></div>
        ${shots.length < 2 ? "" : `<div class="strip">${shots.map((s, i) => `<button data-shot="${esc(s)}" aria-pressed="${!i}" aria-label="Screenshot ${i + 1}"><img alt="" loading="lazy" src="${esc(s)}"></button>`).join("")}</div>`}${credit(g)}` : ""}
        ${g.noUS ? `<p class="note">No US release found under this title, so it may be PAL-only. This is a title match, so a US version with a different name would be missed.</p>` : ""}
        ${g.desc ? `<p class="desc">${esc(g.desc)} <a href="${esc(g.url)}" target="_blank" rel="noopener">Read more on PlayStation DataCenter</a></p>` : ""}
        ${g.mc ? `<p class="scoreline">${score(g)} Metacritic score, PS2 version <span class="credit">(from <a href="https://en.wikipedia.org/wiki/${encodeURIComponent(g.wiki.replace(/ /g, "_"))}" target="_blank" rel="noopener">Wikipedia</a>)</span></p>` : ""}
        ${prices(g)}
        <dl>${facts.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
        ${g.desc ? "" : g.url ? `<p><a href="${esc(g.url)}" target="_blank" rel="noopener">Read the full entry on PlayStation DataCenter</a></p>` : g.source ? `<p class="note">This game isn’t in PlayStation DataCenter’s list. <a href="${esc(g.source)}" target="_blank" rel="noopener">See the source for these facts</a>.</p>` : `<p class="note">PlayStation DataCenter lists this game but has no details page for it yet.</p>`}
      </div></div>`;
    if (!dlg.open) dlg.showModal();
    dlg.scrollTop = 0;
  }
  const route = () => show(decodeURIComponent(location.hash.slice(1)));
  const leave = () => { if (location.hash) history.pushState(null, "", location.pathname + location.search); };

  // ---- quick sort: the undecided games in the current list, one at a time
  const sorter = $("sorter");
  let queue = [], at = 0, changed = false;
  function sortShow() {
    const g = queue[at], n = (x) => x.toLocaleString("en-GB");
    $("sortcount").textContent = g ? `Game ${n(at + 1)} of ${n(queue.length)}` : "";
    const pics = g ? sample(g).map((s) => `<img alt="" src="${esc(s)}">`) : [], half = Math.ceil(pics.length / 2);
    const side = (list) => list.length ? `<div class="shots">${list.join("")}</div>` : "";
    $("sortgame").innerHTML = g ? `${side(pics.slice(0, half))}<div class="sortinfo"><div class="sortcover">${cover(g, true)}</div>
      <div><h2>${esc(g.title)}</h2>
        <p class="meta">${score(g)}${esc([g.year || "", g.genres.join(", "), g.dev, g.playersText].filter(Boolean).join(" · ") || g.id)}</p>
        ${g.desc ? `<p class="desc">${esc(g.desc)} <a href="${esc(g.url)}" target="_blank" rel="noopener">Read more</a></p>` : ""}
        ${g.shots.length ? credit(g) : `<p class="meta">No screenshots available.</p>`}
      </div></div>${side(pics.slice(half))}` : `<div class="sortend"><h2>${queue.length ? "That’s all of them" : "Nothing left to sort here"}</h2>
        <p>${queue.length ? "You’ve reached the end. Any games you skipped will come up again next time." : "Every game in this list already has a pick, or no games match your filters."}</p></div>`;
    $("sortgame").className = g ? `n${pics.length}` : "";
    $("sortgame").scrollTop = 0;
    for (const b of sorter.querySelectorAll(".sortbar button")) {
      const k = b.dataset.sort;
      b.disabled = k === "back" ? !at : !g;
      if (k in PICKS) b.setAttribute("aria-pressed", !!g && has(k, g.id));
    }
    const next = queue[at + 1]; // fetch the next game's pictures early
    if (next) for (const s of [`${COVERS}${next.serials[0]}.jpg`, ...sample(next)]) new Image().src = s;
  }
  function sortDo(k) {
    if (k === "open") {
      queue = shown.filter((g) => !picked(g.id)); at = 0; changed = false;
      sortShow(); sorter.showModal(); return;
    }
    if (k === "close") { sorter.close(); return; }
    if (k === "back") { if (!at) return; at--; }
    else {
      const g = queue[at];
      if (!g) return;
      if (k in PICKS && !has(k, g.id)) { toggle(k, g.id); changed = true; }
      at++;
    }
    sortShow();
  }
  sorter.addEventListener("close", () => { if (changed) apply(); });
  sorter.addEventListener("keydown", (e) => {
    const k = { 1: "nostalgia", 2: "cool", 3: "no", ArrowLeft: "back", ArrowRight: "skip" }[e.key];
    if (!k || e.repeat || e.ctrlKey || e.altKey || e.metaKey) return;
    e.preventDefault(); sortDo(k);
  });

  // ---- events ------------------------------------------------------------
  document.addEventListener("click", (e) => {
    const b = e.target.closest("button, a");
    if (!b) { if (e.target === dlg) dlg.close(); return; }
    const d = b.dataset;
    if (d.sort) sortDo(d.sort);
    else if (d.id) location.hash = d.id;
    else if (d.toggle || d.undo) {
      const id = d.game || d.undo;
      toggle(d.toggle || "no", id); counts();
      // the same game can have a button in the list and on its page
      for (const x of document.querySelectorAll(`[data-toggle][data-game="${id}"]`)) x.setAttribute("aria-pressed", has(x.dataset.toggle, id));
      // shrink the row to an Undo line instead of redrawing, so you keep your place
      const el = b.closest(".row");
      if (el && hiding() && el.classList.contains("gone") !== has("no", id)) {
        const gone = el.classList.toggle("gone");
        hidden += gone ? 1 : -1;
        count(); progress();
        el.querySelector(gone ? "[data-undo]" : "[data-toggle=no]").focus({ preventScroll: true });
      }
    }
    else if (d.shot) {
      dlg.querySelector(".big img").src = d.shot;
      for (const x of dlg.querySelectorAll(".strip button")) x.setAttribute("aria-pressed", x === b);
    } else if (d.view) {
      view = d.view; apply();
      try { localStorage.setItem(VIEW, view); } catch { /* this visit only */ }
    } else if (b.matches(".close")) dlg.close();
    else if ("list" in d) { list = d.list; counts(); apply(); }
    else if (b.id === "random") {
      const pool = hiding() ? shown.filter((g) => !has("no", g.id)) : shown;
      if (pool.length) location.hash = pool[Math.floor(Math.random() * pool.length)].id;
    }
    else if (b.id === "clear" || b.id === "home") {
      e.preventDefault(); $("form").reset();
      if (b.id === "home") { $("q").value = ""; list = ""; counts(); }
      apply();
    }
  });
  dlg.addEventListener("close", () => { leave(); if (list) apply(); });
  addEventListener("hashchange", route);
  addEventListener("popstate", () => { if (!location.hash && dlg.open) dlg.close(); });
  $("form").addEventListener("change", apply);
  $("form").addEventListener("submit", (e) => e.preventDefault());
  $("sort").addEventListener("change", apply);
  let timer; $("q").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(apply, 120); });
  addEventListener("claude:export", (e) => e.detail.setRows("#grid", games.map((g) => ({
    Title: g.title, Serials: g.serials.join(", "), Genre: g.genre || "", Developer: g.dev || "", Publisher: g.pub || "",
    Released: g.date || "", Languages: g.langs.join(", "), Lists: Object.keys(LISTS).filter((k) => has(k, g.id)).map((k) => LISTS[k]).join(", "), "My pick": PICKS[picked(g.id)] || "", Link: g.url || "",
  }))));

  if (matchMedia("(max-width: 860px)").matches) $("filters").open = false;
  if (oldWish.length) $("mine").add(new Option("Old wishlist", "wish"));
  if (DB.generated) $("stamp").textContent = `Data collected ${when(DB.generated)}.`;
  counts(); apply(); watcher.observe($("more")); route();
}
