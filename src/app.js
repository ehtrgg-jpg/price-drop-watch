(function () {
  "use strict";
  var KEY = "pdw-fav";
  function load() { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } }
  function save(f) { try { localStorage.setItem(KEY, JSON.stringify(f)); } catch (e) {} }
  var fav = load();
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var yen = function (n) { return n.toLocaleString("ja-JP") + "円"; };

  var toastEl, toastT;
  function toast(msg, undo) {
    if (!toastEl) { toastEl = document.createElement("div"); toastEl.className = "toast"; toastEl.setAttribute("role", "status"); document.body.appendChild(toastEl); }
    toastEl.textContent = msg; toastEl.hidden = false;
    if (undo) {
      var u = document.createElement("button"); u.type = "button"; u.textContent = "元に戻す";
      u.addEventListener("click", function () { undo(); toastEl.hidden = true; });
      toastEl.appendChild(u);
    }
    clearTimeout(toastT); toastT = setTimeout(function () { toastEl.hidden = true; }, undo ? 4000 : 2600);
  }

  function sync() {
    var n = Object.keys(fav).length;
    $$("[data-favcount]").forEach(function (e) {
      if (e.textContent !== String(n)) { var l = e.closest(".favlink"); if (l) { l.classList.remove("bump"); void l.offsetWidth; l.classList.add("bump"); } }
      e.textContent = n;
    });
    $$(".favlink").forEach(function (l) { l.setAttribute("aria-label", "お気に入り（" + n + "件）"); });
    $$(".fav").forEach(function (b) {
      b.setAttribute("aria-pressed", !!fav[b.dataset.code]);
      b.setAttribute("aria-label", "お気に入り");
    });
  }

  document.addEventListener("click", function (e) {
    var b = e.target.closest(".fav");
    if (b) {
      e.preventDefault();
      var c = b.dataset.code;
      var prev = fav[c];
      var restore = function () { if (prev) fav[c] = prev; else delete fav[c]; save(fav); sync(); if (window.renderFav) window.renderFav(); };
      if (prev) { delete fav[c]; toast("お気に入りから外しました", restore); }
      else {
        var d = b.dataset;
        fav[c] = { n: d.name, i: d.img, u: d.url, pg: d.page || "", p: +d.price, t: Date.now() };
        var first = false; try { first = !localStorage.getItem("pdw-favtip"); localStorage.setItem("pdw-favtip", "1"); } catch (e2) {}
        toast(first ? "お気に入りに追加しました。値下がりすると、次に開いたときにお知らせします" : "お気に入りに追加しました", restore);
      }
      save(fav); sync(); if (window.renderFav) window.renderFav();
      return;
    }
    var s = e.target.closest("[data-share]");
    if (s) {
      e.preventDefault();
      var data = { title: document.title, url: location.href };
      if (navigator.share) { navigator.share(data).catch(function () {}); }
      else if (navigator.clipboard) { navigator.clipboard.writeText(location.href).then(function () { toast("リンクをコピーしました"); }); }
    }
  });

  // 並べ替え・絞り込み（JSが無くても一覧はそのまま読める）
  var tools = document.querySelector(".tools");
  if (tools) {
    var q = tools.querySelector("[name=q]"), sort = tools.querySelector("[name=sort]"),
      g = tools.querySelector("[name=g]"), only = tools.querySelector("[name=drop]");
    var grids = $$(".grid[data-sortable]");
    grids.forEach(function (grid) { $$(".card", grid).forEach(function (c, i) { c.dataset.i = i; }); });
    var keys = {
      i: function (c) { return +c.dataset.i; },
      drop: function (c) { return -c.dataset.drop || 0; },
      off: function (c) { return -c.dataset.off || 0; },
      rank: function (c) { return +c.dataset.rank; },
      up: function (c) { return -c.dataset.up; },
      cheap: function (c) { return +c.dataset.price; },
      exp: function (c) { return -c.dataset.price; },
      rev: function (c) { return -c.dataset.rev; }
    };
    function apply() {
      var words = (q && q.value || "").toLowerCase().split(/\s+/).filter(Boolean);
      var k = keys[sort ? sort.value : "i"] || keys.i, gv = g ? g.value : "", od = only && only.checked;
      var shown = 0;
      grids.forEach(function (grid) {
        var cards = $$(".card", grid);
        cards.sort(function (a, b) { return (k(a) - k(b)) || (a.dataset.i - b.dataset.i); });
        var vis = 0;
        cards.forEach(function (c) {
          var ok = words.every(function (w) { return c.dataset.q.indexOf(w) >= 0; }) &&
            (!gv || c.dataset.g === gv) && (!od || +c.dataset.drop > 0);
          c.hidden = !ok; if (ok) vis++;
          grid.appendChild(c);
        });
        var em = grid.nextElementSibling;
        if (em && em.classList.contains("none")) em.hidden = vis > 0;
        if (!grid.closest("section[hidden]")) shown += vis;
      });
      var cnt = document.querySelector(".count");
      if (cnt) cnt.textContent = shown + "件を表示";
    }
    [q, sort, g, only].forEach(function (el) { if (el) el.addEventListener(el === q ? "input" : "change", apply); });
    window.__applyTools = apply;
  }

  // 値下げ／急上昇／新着のタブ（JSが無いときは3つとも縦に並ぶ）
  var tabs = $$(".tabs a");
  if (tabs.length) {
    var show = function (id, push) {
      tabs.forEach(function (t) { t.setAttribute("aria-selected", t.getAttribute("href") === "#" + id); });
      $$("section[data-tab]").forEach(function (s) { s.hidden = s.id !== id; });
      if (push) history.replaceState(null, "", "#" + id);
      if (window.__applyTools) window.__applyTools();
    };
    tabs.forEach(function (t) { t.addEventListener("click", function (e) { e.preventDefault(); show(t.getAttribute("href").slice(1), true); }); });
    window.addEventListener("hashchange", function () {
      var el = document.getElementById(location.hash.slice(1));
      if (el && el.dataset.tab) show(el.id);
    });
    var h = location.hash.slice(1);
    show(document.getElementById(h) && document.getElementById(h).dataset.tab ? h : tabs[0].getAttribute("href").slice(1));
  }

  // お気に入りの値下がり：毎朝の価格（items.json）と、登録したときの価格を比べる
  var prices = null;
  function getPrices() {
    if (prices) return Promise.resolve(prices);
    return fetch("items.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (j) { prices = j; return j; });
  }
  function favNotice() {
    var el = document.querySelector("[data-favnotice]");
    if (!el || !Object.keys(fav).length) return;
    getPrices().then(function (j) {
      var n = Object.keys(fav).filter(function (c) { return j.items[c] && j.items[c][0] < fav[c].p; }).length;
      if (n) { el.querySelector("span").textContent = "お気に入りの" + n + "商品が、登録したときより値下がりしています"; el.hidden = false; }
    }).catch(function () {});
  }

  window.renderFav = function () {
    var box = document.getElementById("favlist");
    if (!box) return;
    var codes = Object.keys(fav).sort(function (a, b) { return fav[b].t - fav[a].t; });
    var empty = document.getElementById("favempty");
    empty.hidden = codes.length > 0;
    if (!codes.length) { box.innerHTML = ""; return; }
    getPrices().then(function (j) {
      box.innerHTML = "";
      codes.forEach(function (c) {
        var f = fav[c], now = j.items[c], cur = now ? now[0] : null;
        var card = document.createElement("article"); card.className = "card";
        var diff = cur === null ? null : cur - f.p;
        var status = cur === null ? '<span class="vd">本日はランキング圏外</span>'
          : diff < 0 ? '<span class="vd good">登録時より' + yen(-diff) + '値下がり</span>'
          : diff > 0 ? '<span class="vd bad">登録時より' + yen(diff) + '値上がり</span>'
          : '<span class="vd">登録時から変わらず</span>';
        var page = (now && now[1]) || f.pg;
        var esc = function (s) { var d = document.createElement("div"); d.textContent = s || ""; return d.innerHTML; };
        var off = diff < 0 ? '<span class="badge d">−' + yen(-diff) + "</span>" : "";
        card.innerHTML =
          '<button class="fav" type="button" aria-pressed="true" aria-label="お気に入りから外す" data-code="' + esc(c) + '">' + STAR + "</button>" +
          '<div class="media">' + (f.i ? '<img src="' + esc(f.i) + '" alt="" loading="lazy">' : '<span class="noimg"></span>') + "</div>" +
          '<div class="body"><div class="badges">' + off + "</div>" +
          '<h3 class="title"><a href="' + esc(page || f.u) + '"' + (page ? "" : ' target="_blank" rel="sponsored nofollow noopener"') + ">" + esc(f.n) + "</a></h3>" +
          '<div class="figs"><span class="price">' + (cur === null ? "—" : cur.toLocaleString("ja-JP") + "<small>円</small>") + "</span>" + (diff ? "<s>" + yen(f.p) + "</s>" : "") + "</div>" +
          '<div class="shop">登録時 ' + yen(f.p) + "（" + new Date(f.t).toLocaleDateString("ja-JP") + "）</div>" +
          '<div class="trend">' + status + "</div>" +
          '<div class="actions"><span class="hint">' + (page ? "価格推移" : "商品ページを見る") + "</span>" +
          (page ? '<a class="lk" href="' + esc(f.u) + '" target="_blank" rel="sponsored nofollow noopener">商品ページ</a>' : "") + "</div></div>";
        box.appendChild(card);
      });
      var upd = document.querySelector("[data-updated]");
      if (upd && j.date) upd.textContent = j.date;
    }).catch(function () { box.innerHTML = '<p class="empty">価格データを読み込めませんでした。時間をおいて開き直してください。</p>'; });
  };
  var STAR = (document.querySelector(".fav") || { innerHTML: "★" }).innerHTML;
  var starTpl = document.getElementById("star-tpl");
  if (starTpl) STAR = starTpl.innerHTML;

  // 表示の切り替え（リスト／グリッド）。スマホはリストが標準。選んだ表示は端末に記憶する
  var VKEY = "pdw-view";
  function setView(v, keep) {
    document.body.classList.toggle("list", v === "list");
    $$("[data-view]").forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.view === v); });
    if (keep) { try { localStorage.setItem(VKEY, v); } catch (e) {} }
  }
  var saved = null; try { saved = localStorage.getItem(VKEY); } catch (e) {}
  setView(saved || (matchMedia("(max-width: 759px)").matches ? "list" : "grid"));
  $$("[data-view]").forEach(function (b) { b.addEventListener("click", function () { setView(b.dataset.view, true); }); });

  // PC：ジャンルの列を横に送るボタン（送れる余地があるときだけ出す）
  var nav = document.querySelector("nav.cats"), nx = document.querySelector(".navnext");
  if (nav && nx) {
    var upd = function () { nx.hidden = nav.scrollLeft + nav.clientWidth >= nav.scrollWidth - 4; };
    nx.addEventListener("click", function () { nav.scrollBy({ left: 320, behavior: "smooth" }); });
    nav.addEventListener("scroll", upd, { passive: true }); window.addEventListener("resize", upd); upd();
    var on = nav.querySelector(".on"); if (on && on.offsetLeft > nav.clientWidth - 80) nav.scrollLeft = on.offsetLeft - 16;
  }

  // 「すべて表示」：折りたたんだ一覧を開く。絞り込み中は全部見せる
  function unclip(sec) { sec.classList.remove("clip"); var b = sec.querySelector("[data-more]"); if (b) b.hidden = true; }
  $$("[data-more]").forEach(function (b) { b.addEventListener("click", function () { unclip(b.closest("section")); }); });
  $$(".tools [name=q], .tools [name=g], .tools [name=sort]").forEach(function (el) {
    el.addEventListener(el.name === "q" ? "input" : "change", function () { $$("section.clip").forEach(unclip); });
  });

  // 固定ヘッダーの高さ（セクション見出しをその下に固定する）
  var top = document.querySelector(".top");
  function setTop() {
    var sticky = top && getComputedStyle(top).position === "sticky";
    document.documentElement.style.setProperty("--top", (sticky ? top.offsetHeight : 0) + "px");
  }
  setTop(); window.addEventListener("resize", setTop);

  sync(); favNotice(); window.renderFav();
  // 押したカードの画像だけに名前を付け、推移ページの画像へつなぐ（同じ名前が2つあると遷移が無効になるため）
  document.addEventListener("click", function (e) {
    var a = e.target.closest(".card .title a, .card .ml");
    if (!a || a.target === "_blank" || e.metaKey || e.ctrlKey || e.shiftKey) return;
    var img = a.closest(".card").querySelector(".media img");
    if (img && !matchMedia("(prefers-reduced-motion: reduce)").matches) img.style.viewTransitionName = "pimg";
  });
  addEventListener("pageshow", function () { document.querySelectorAll(".card .media img").forEach(function (i) { i.style.viewTransitionName = ""; }); });
  // ジャンルの一覧：外を押すか Esc で閉じる
  document.addEventListener("click", function (e) {
    document.querySelectorAll("details.catdd[open]").forEach(function (d) { if (!d.contains(e.target)) d.open = false; });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") document.querySelectorAll("details.catdd[open]").forEach(function (d) { d.open = false; d.querySelector("summary").focus(); });
  });
  document.querySelectorAll("nav.cats").forEach(function (n) {
    function edge() { n.classList.toggle("fl", n.scrollLeft > 4); n.classList.toggle("fr", n.scrollLeft + n.clientWidth < n.scrollWidth - 4); }
    n.addEventListener("scroll", edge, { passive: true }); addEventListener("resize", edge); edge(); setTimeout(edge, 300);
  });
  if (window.__applyTools && !tabs.length) window.__applyTools();
})();
