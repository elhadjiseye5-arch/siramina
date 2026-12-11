/* SIRAMINA — vitrine & parcours de commande */
(function () {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const app = $("#app");
  const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  let S = null; // réglages boutique
  let currency = localStorage.getItem("sir_cur") || "XOF";
  let cart = JSON.parse(localStorage.getItem("sir_cart") || "[]");
  const productCache = {};

  const MEASURES = [
    ["cou", "Tour de cou"], ["epaules", "Largeur d'épaules"], ["poitrine", "Tour de poitrine"],
    ["taille", "Tour de taille"], ["hanches", "Tour de hanches"], ["bras", "Tour de bras"],
    ["manche", "Longueur de manche"], ["haut", "Longueur du haut"], ["bas", "Longueur pantalon / jupe"],
    ["cuisse", "Tour de cuisse"], ["hauteur", "Votre taille (hauteur)"],
  ];
  const COUNTRIES = {
    "Sénégal": "SN", "France": "EU", "Italie": "EU", "Espagne": "EU", "Belgique": "EU", "Allemagne": "EU",
    "Royaume-Uni": "EU", "Suisse": "EU", "Portugal": "EU", "Pays-Bas": "EU",
    "États-Unis": "AM", "Canada": "AM",
    "Côte d'Ivoire": "AF", "Mali": "AF", "Gambie": "AF", "Mauritanie": "AF", "Guinée": "AF", "Guinée-Bissau": "AF",
    "Maroc": "AF", "Burkina Faso": "AF", "Cameroun": "AF", "Gabon": "AF", "Bénin": "AF", "Togo": "AF", "Niger": "AF",
    "Autre pays": "XX",
  };
  const ZONE_FOR = { EU: ["europe"], AM: ["amerique"], AF: ["afrique"], XX: ["monde"], SN: ["dakar", "senegal", "boutique"] };

  /* ------------------------------------------------------------ utilitaires */
  function money(xof, opts = {}) {
    xof = Number(xof) || 0;
    const fcfa = xof.toLocaleString("fr-FR").replace(/ | /g, " ") + " FCFA";
    if (currency === "XOF" || !S) return fcfa;
    const rate = S.rates[currency] || 1;
    const v = (xof / rate).toLocaleString("fr-FR", { maximumFractionDigits: currency === "EUR" ? 2 : 0, minimumFractionDigits: 0 });
    const sym = currency === "EUR" ? " €" : " $";
    return opts.plain ? "≈ " + v + sym : "≈ " + v + sym + (opts.sub === false ? "" : "<small>" + fcfa + "</small>");
  }
  function toast(msg) {
    const t = $("#toast");
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(t._h);
    t._h = setTimeout(() => t.classList.remove("show"), 2600);
  }
  async function api(path, opts = {}) {
    const res = await fetch("/api" + path, {
      headers: opts.body ? { "Content-Type": "application/json" } : {},
      ...opts,
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Une erreur est survenue. Réessayez.");
    return data;
  }
  function waLink(text, idx = 0) {
    const num = (S && S.whatsapp[idx] || "+221770294343").replace(/\D/g, "");
    return "https://wa.me/" + num + "?text=" + encodeURIComponent(text);
  }
  function cover(p) {
    const img = (p.media || []).find((m) => m.kind === "image");
    return img ? img.url : null;
  }
  function placeholder() {
    return '<div class="placeholder"><img src="/img/logo.jpg" alt=""></div>';
  }
  function saveCart() {
    localStorage.setItem("sir_cart", JSON.stringify(cart));
    const n = cart.reduce((a, i) => a + i.qty, 0);
    const b = $("#cartCount");
    b.textContent = n;
    b.classList.toggle("zero", n === 0);
  }
  function cartTotal() { return cart.reduce((a, i) => a + i.price * i.qty, 0); }
  async function getProduct(id) {
    if (!productCache[id]) productCache[id] = await api("/products/" + id);
    return productCache[id];
  }
  const ICONS = {
    wa: '<svg viewBox="0 0 32 32" fill="currentColor"><path d="M16 3a13 13 0 0 0-11.2 19.6L3 29l6.6-1.7A13 13 0 1 0 16 3zm0 23.7c-2 0-4-.6-5.7-1.6l-.4-.2-3.9 1 1-3.8-.3-.4A10.7 10.7 0 1 1 16 26.7zm5.9-8c-.3-.2-1.9-1-2.2-1s-.5-.2-.7.2-.8 1-1 1.2-.4.2-.7 0a8.8 8.8 0 0 1-4.4-3.8c-.3-.6.3-.5 1-1.7.1-.2 0-.4 0-.6l-1-2.4c-.3-.6-.5-.5-.7-.5h-.6c-.2 0-.6 0-.9.4s-1.2 1.1-1.2 2.8 1.2 3.2 1.4 3.4 2.4 3.6 5.7 5c2.1.9 3 1 4 .8.7-.1 1.9-.8 2.2-1.5s.3-1.4.2-1.5-.3-.2-.6-.4z"/></svg>',
    play: '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>',
    fb: '<svg viewBox="0 0 24 24"><path d="M14 8h3V4h-3c-2.8 0-4 1.7-4 4.3V10H7v4h3v8h4v-8h3l1-4h-4V8.6c0-.4.3-.6.6-.6z"/></svg>',
    ig: '<svg viewBox="0 0 24 24"><path d="M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10zm0 8.2a3.2 3.2 0 1 1 0-6.4 3.2 3.2 0 0 1 0 6.4zM17.3 5.5a1.2 1.2 0 1 0 0 2.4 1.2 1.2 0 0 0 0-2.4zM12 2c-2.7 0-3 0-4.1.1C4.2 2.3 2.3 4.2 2.1 7.9 2 9 2 9.3 2 12s0 3 .1 4.1c.2 3.7 2.1 5.6 5.8 5.8 1.1.1 1.4.1 4.1.1s3 0 4.1-.1c3.7-.2 5.6-2.1 5.8-5.8.1-1.1.1-1.4.1-4.1s0-3-.1-4.1c-.2-3.7-2.1-5.6-5.8-5.8C15 2 14.7 2 12 2z"/></svg>',
    tt: '<svg viewBox="0 0 24 24"><path d="M16.6 5.8A4.3 4.3 0 0 1 15.5 3h-3.1v12.4a2.6 2.6 0 1 1-2.6-2.6c.3 0 .5 0 .8.1V9.7a5.7 5.7 0 1 0 4.9 5.7V9.1a7.3 7.3 0 0 0 4.3 1.4V7.4a4.3 4.3 0 0 1-3.2-1.6z"/></svg>',
  };

  /* ------------------------------------------------------------ carte produit */
  function card(p) {
    const c = cover(p);
    const hasVideo = (p.media || []).some((m) => m.kind === "video");
    const firstVideo = !c && hasVideo ? (p.media || []).find((m) => m.kind === "video") : null;
    const visual = c ? `<img src="${esc(c)}" alt="${esc(p.name)}" loading="lazy">`
      : firstVideo ? `<video src="${esc(firstVideo.url)}#t=0.5" muted playsinline preload="metadata"></video>` : placeholder();
    return `<a class="card fade-in" href="#/produit/${p.id}">
      <div class="ph">${visual}
        ${p.old_price ? '<span class="tag">Promo</span>' : p.custom ? '<span class="tag">Sur mesure</span>' : ""}
        ${hasVideo ? `<span class="play-ico" title="Vidéo disponible">${ICONS.play}</span>` : ""}
      </div>
      <div>
        <div class="meta">${esc(p.category || "")}</div>
        <h3>${esc(p.name)}</h3>
        <div class="price">${money(p.price, { sub: false })}${p.old_price ? `<del>${money(p.old_price, { sub: false })}</del>` : ""}</div>
      </div>
    </a>`;
  }
  const skeletons = (n) => Array.from({ length: n }, () => '<div class="skeleton"></div>').join("");

  /* ------------------------------------------------------------ pages */
  const pages = {};

  pages.home = async () => {
    app.innerHTML = `
    <section class="hero"><div class="wrap hero-in">
      <div class="fade-in">
        <span class="eyebrow">Maison de couture · Dakar</span>
        <h1>${esc(S.hero_title).replace(/africaine/i, "<em>africaine</em>")}</h1>
        <p>${esc(S.hero_text)}</p>
        <div class="hero-cta">
          <a href="#/boutique" class="btn">Voir la collection</a>
          <a href="${waLink("Bonjour SIRAMINA, je souhaite avoir des informations sur vos tenues.")}" target="_blank" rel="noopener" class="btn ghost">${ICONS.wa} Commander sur WhatsApp</a>
        </div>
        <div class="trust"><span>Confection sur mesure</span><span>Paiement Wave & Orange Money</span><span>Livraison diaspora</span></div>
      </div>
      <div class="hero-art"><img src="/img/logo.jpg" alt="SIRAMINA"></div>
    </div></section>

    <section class="section"><div class="wrap">
      <div class="section-head"><div><span class="eyebrow">Nos univers</span><h2>Trouvez votre style</h2></div></div>
      <div class="cats">${S.categories.map((c) => `<a class="cat" href="#/boutique?c=${encodeURIComponent(c)}"><b>${esc(c)}</b><span>Découvrir →</span></a>`).join("")}</div>
    </div></section>

    <section class="section" style="padding-top:0"><div class="wrap">
      <div class="section-head"><div><span class="eyebrow">Vitrine</span><h2>Nos coups de cœur</h2></div><a href="#/boutique" class="btn ghost small">Tout voir</a></div>
      <div class="grid" id="featured">${skeletons(4)}</div>
    </div></section>

    <section class="section band"><div class="wrap">
      <div class="section-head"><div><span class="eyebrow">Simple & rapide</span><h2>Commander en 3 étapes</h2></div></div>
      <div class="steps3">
        <div><h3>Choisissez</h3><p>Regardez les photos et vidéos, choisissez votre taille ou donnez vos mesures pour du sur mesure.</p></div>
        <div><h3>Indiquez où livrer</h3><p>Votre nom, votre numéro WhatsApp et votre adresse. C'est tout, pas besoin de créer de compte.</p></div>
        <div><h3>Payez facilement</h3><p>Wave, Orange Money, à la livraison à Dakar, ou transfert depuis l'étranger. Nous vous confirmons par WhatsApp.</p></div>
      </div>
    </div></section>

    <section class="section"><div class="wrap band-in" style="padding:0">
      <div>
        <span class="eyebrow">Diaspora</span>
        <h2>Où que vous soyez, habillez-vous SIRAMINA</h2>
        <p class="muted">Prix affichés en FCFA, en euros ou en dollars. Nous expédions vos tenues en Europe, en Amérique et en Afrique, avec suivi de commande en ligne.</p>
        <div class="flags"><span>France</span><span>Italie</span><span>Espagne</span><span>Belgique</span><span>États-Unis</span><span>Canada</span><span>Côte d'Ivoire</span><span>Et plus…</span></div>
      </div>
      <div class="box">
        <h3>Une question avant de commander ?</h3>
        <p class="muted">Notre équipe vous répond directement sur WhatsApp, en français ou en wolof.</p>
        <a class="btn wa block" target="_blank" rel="noopener" href="${waLink("Bonjour SIRAMINA, j'ai une question :")}">${ICONS.wa} Écrire sur WhatsApp</a>
      </div>
    </div></section>`;
    try {
      let list = await api("/products?featured=1");
      if (!list.length) list = await api("/products");
      $("#featured").innerHTML = list.slice(0, 8).map(card).join("") || '<p class="muted">La collection arrive très bientôt.</p>';
    } catch (e) { $("#featured").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
  };

  pages.boutique = async (params) => {
    const cat = params.get("c") || "";
    const gender = params.get("g") || "";
    app.innerHTML = `<div class="wrap page">
      <span class="eyebrow">Boutique</span><h1 style="font-size:clamp(2rem,5vw,3rem)">${esc(cat || "Toute la collection")}</h1>
      <div class="chips" id="cats">
        <button class="chip ${!cat ? "on" : ""}" data-c="">Tout</button>
        ${S.categories.map((c) => `<button class="chip ${c === cat ? "on" : ""}" data-c="${esc(c)}">${esc(c)}</button>`).join("")}
      </div>
      <div class="chips" id="genders" style="margin-top:-12px">
        ${["", "Homme", "Femme", "Enfant"].map((g) => `<button class="chip ${g === gender ? "on" : ""}" data-g="${g}">${g || "Homme & Femme"}</button>`).join("")}
      </div>
      <div class="grid" id="list">${skeletons(8)}</div>
    </div>`;
    const go = (c, g) => { const q = new URLSearchParams(); if (c) q.set("c", c); if (g) q.set("g", g); location.hash = "#/boutique" + (q.toString() ? "?" + q : ""); };
    $$("#cats .chip").forEach((b) => (b.onclick = () => go(b.dataset.c, gender)));
    $$("#genders .chip").forEach((b) => (b.onclick = () => go(cat, b.dataset.g)));
    try {
      let list = await api("/products" + (cat ? "?category=" + encodeURIComponent(cat) : ""));
      if (gender) list = list.filter((p) => p.gender === gender || p.gender === "Mixte");
      $("#list").innerHTML = list.map(card).join("") || `<div class="empty" style="grid-column:1/-1"><img src="/img/logo.jpg" alt=""><p class="muted">Aucun article dans cette sélection pour le moment.</p><a class="btn ghost" href="#/boutique">Voir toute la collection</a></div>`;
    } catch (e) { $("#list").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
  };

  pages.produit = async (params, id) => {
    app.innerHTML = '<div class="wrap loader">Chargement…</div>';
    let p;
    try { p = await getProduct(id); } catch (e) {
      app.innerHTML = `<div class="wrap empty"><img src="/img/logo.jpg" alt=""><h2>Article introuvable</h2><a class="btn" href="#/boutique">Retour à la boutique</a></div>`;
      return;
    }
    const st = { size: p.sizes.length === 1 ? p.sizes[0] : "", color: p.colors.length === 1 ? p.colors[0] : "", fit: "standard", qty: 1, mi: 0, later: false };
    const media = p.media || [];
    const mediaEl = (m, full) => m.kind === "video"
      ? `<video src="${esc(m.url)}" ${full ? "controls playsinline autoplay muted loop" : "muted playsinline preload='metadata'"}></video>`
      : `<img src="${esc(m.url)}" alt="${esc(p.name)}">`;

    app.innerHTML = `<div class="wrap">
      <div class="breadcrumb"><a href="#/boutique">Boutique</a> › <a href="#/boutique?c=${encodeURIComponent(p.category || "")}">${esc(p.category || "")}</a> › ${esc(p.name)}</div>
      <div class="product fade-in">
        <div>
          <div class="gallery-main" id="gmain">${media.length ? mediaEl(media[0], true) : placeholder()}</div>
          ${media.length > 1 ? `<div class="thumbs">${media.map((m, i) => `<button class="thumb ${i === 0 ? "on" : ""}" data-i="${i}" aria-label="${m.kind === "video" ? "Voir la vidéo" : "Voir la photo " + (i + 1)}">${mediaEl(m)}${m.kind === "video" ? `<span class="play-ico">${ICONS.play}</span>` : ""}</button>`).join("")}</div>` : ""}
        </div>
        <div class="pinfo">
          <span class="eyebrow">${esc(p.category || "")}${p.gender && p.gender !== "Mixte" ? " · " + esc(p.gender) : ""}</span>
          <h1 style="font-size:clamp(2rem,4.5vw,3rem)">${esc(p.name)}</h1>
          <div class="price">${money(p.price)}${p.old_price ? `<del>${money(p.old_price, { sub: false })}</del>` : ""}</div>
          <p class="desc">${esc(p.description)}</p>

          ${p.custom ? `<div class="opt"><div class="opt-label">1. Comment voulez-vous votre tenue ?</div>
            <div class="fit-switch">
              <button class="choice on" data-fit="standard"><b>Taille standard</b><small>Je choisis ma taille</small></button>
              <button class="choice" data-fit="mesure"><b>Sur mesure</b><small>Cousue à mes mesures</small></button>
            </div></div>` : ""}

          <div class="opt" id="sizeBox"><div class="opt-label">${p.custom ? "2" : "1"}. Choisissez votre taille <a href="#/sur-mesure" class="muted" style="font-size:.85rem;text-decoration:underline">Guide des tailles</a></div>
            <div class="choices" id="sizes">${p.sizes.map((s) => `<button class="choice ${st.size === s ? "on" : ""}" data-v="${esc(s)}">${esc(s)}</button>`).join("") || '<span class="muted">Taille unique</span>'}</div>
          </div>

          <div class="opt" id="measBox" hidden><div class="opt-label">2. Vos mesures <small>en centimètres</small></div>
            <div class="help">Mesurez-vous avec un mètre ruban, ou faites-vous aider. Pas sûr(e) ? Cochez la case ci-dessous : nous vous appellerons pour prendre vos mesures.</div>
            <label class="rcard" style="margin:12px 0"><input type="checkbox" id="later"><span><b>Je donnerai mes mesures plus tard</b><small>Par WhatsApp, au téléphone ou à l'atelier</small></span></label>
            <div class="meas" id="measFields">${MEASURES.map(([k, l]) => `<div class="field"><label for="m_${k}">${l}</label><input type="number" inputmode="decimal" id="m_${k}" data-k="${esc(l)}" placeholder="cm" min="0" max="300"></div>`).join("")}</div>
          </div>

          ${p.colors.length ? `<div class="opt"><div class="opt-label">Couleur</div><div class="choices" id="colors">${p.colors.map((c) => `<button class="choice ${st.color === c ? "on" : ""}" data-v="${esc(c)}">${esc(c)}</button>`).join("")}</div></div>` : ""}

          <div class="opt"><div class="opt-label">Quantité</div>
            <div class="qty"><button id="qm" aria-label="Moins">−</button><span id="qv">1</span><button id="qp" aria-label="Plus">+</button></div>
          </div>
          <div class="err" id="perr"></div>
          <div class="actions">
            <button class="btn block" id="addCart">Ajouter au panier</button>
            <button class="btn ghost block" id="buyNow">Commander maintenant</button>
            <a class="btn wa block" id="waProd" target="_blank" rel="noopener">${ICONS.wa} Commander par WhatsApp</a>
          </div>
          <div class="perks">
            ${p.delay ? `<div>Délai : ${esc(p.delay)}</div>` : ""}
            <div>Paiement Wave, Orange Money ou à la livraison (Sénégal)</div>
            <div>Livraison au Sénégal et à l'international</div>
            <div>Une question ? Nous répondons sur WhatsApp</div>
          </div>
        </div>
      </div>
    </div>`;

    $$(".thumb").forEach((t) => (t.onclick = () => {
      $$(".thumb").forEach((x) => x.classList.remove("on"));
      t.classList.add("on");
      $("#gmain").innerHTML = mediaEl(media[+t.dataset.i], true);
    }));
    const pick = (box, key) => box && $$(".choice", box).forEach((b) => (b.onclick = () => {
      $$(".choice", box).forEach((x) => x.classList.remove("on"));
      b.classList.add("on"); st[key] = b.dataset.v; $("#perr").textContent = ""; updWa();
    }));
    pick($("#sizes"), "size");
    pick($("#colors"), "color");
    $$("[data-fit]").forEach((b) => (b.onclick = () => {
      $$("[data-fit]").forEach((x) => x.classList.remove("on"));
      b.classList.add("on"); st.fit = b.dataset.fit;
      $("#sizeBox").hidden = st.fit === "mesure";
      $("#measBox").hidden = st.fit !== "mesure";
      $("#perr").textContent = ""; updWa();
    }));
    $("#later").onchange = (e) => { st.later = e.target.checked; $("#measFields").style.opacity = st.later ? .35 : 1; };
    $("#qm").onclick = () => { st.qty = Math.max(1, st.qty - 1); $("#qv").textContent = st.qty; };
    $("#qp").onclick = () => { st.qty = Math.min(20, st.qty + 1); $("#qv").textContent = st.qty; };

    function measurements() {
      const m = {};
      $$("#measFields input").forEach((i) => { if (i.value) m[i.dataset.k] = i.value + " cm"; });
      return m;
    }
    function validate() {
      if (st.fit === "standard" && p.sizes.length && !st.size) return "Merci de choisir votre taille.";
      if (st.fit === "mesure" && !st.later && Object.keys(measurements()).length < 3) return "Merci de remplir au moins 3 mesures, ou de cocher « Je donnerai mes mesures plus tard ».";
      if (p.colors.length > 1 && !st.color) return "Merci de choisir une couleur.";
      return "";
    }
    function updWa() {
      const txt = `Bonjour SIRAMINA, je souhaite commander :\n• ${p.name}\n• ${st.fit === "mesure" ? "Sur mesure" : "Taille : " + (st.size || "à préciser")}${st.color ? "\n• Couleur : " + st.color : ""}\n• Prix : ${money(p.price, { plain: true, sub: false }).replace(/<[^>]+>/g, "")}\n${location.origin}/#/produit/${p.id}`;
      $("#waProd").href = waLink(txt);
    }
    updWa();
    function add() {
      const err = validate();
      if (err) { $("#perr").textContent = err; $("#perr").scrollIntoView({ block: "center", behavior: "smooth" }); return false; }
      const meas = st.fit === "mesure" ? (st.later ? { "Mesures": "À prendre plus tard (WhatsApp / atelier)" } : measurements()) : {};
      const key = [p.id, st.fit, st.size, st.color, JSON.stringify(meas)].join("|");
      const ex = cart.find((i) => i.key === key);
      if (ex) ex.qty = Math.min(20, ex.qty + st.qty);
      else cart.push({ key, id: p.id, name: p.name, price: p.price, img: cover(p), qty: st.qty, size: st.fit === "mesure" ? "" : st.size, color: st.color, fit: st.fit === "mesure" ? "Sur mesure" : "Standard", measurements: meas });
      saveCart();
      return true;
    }
    $("#addCart").onclick = () => { if (add()) toast("✓ Ajouté au panier"); };
    $("#buyNow").onclick = () => { if (add()) location.hash = "#/commande"; };
  };

  pages.panier = () => {
    if (!cart.length) {
      app.innerHTML = `<div class="wrap empty fade-in"><img src="/img/logo.jpg" alt=""><h2>Votre panier est vide</h2><p class="muted">Parcourez la collection et ajoutez vos tenues préférées.</p><a class="btn" href="#/boutique">Voir la collection</a></div>`;
      return;
    }
    app.innerHTML = `<div class="wrap page fade-in"><h1 style="font-size:clamp(2rem,5vw,3rem)">Mon panier</h1>
      <div class="layout">
        <div class="box">${cart.map((i, idx) => `<div class="line">
          <div class="ph">${i.img ? `<img src="${esc(i.img)}" alt="">` : placeholder()}</div>
          <div><h4>${esc(i.name)}</h4>
            <div class="meta">${i.fit === "Sur mesure" ? "Sur mesure" : i.size ? "Taille " + esc(i.size) : ""}${i.color ? " · " + esc(i.color) : ""}</div>
            <div class="price" style="font-size:1rem;margin:4px 0">${money(i.price, { sub: false })}</div>
            <button class="link-btn" data-rm="${idx}">Retirer</button>
          </div>
          <div class="qty"><button data-m="${idx}" aria-label="Moins">−</button><span>${i.qty}</span><button data-p="${idx}" aria-label="Plus">+</button></div>
        </div>`).join("")}</div>
        <div class="box sticky">
          <h3>Récapitulatif</h3>
          <div class="sum-row"><span>Articles</span><span>${money(cartTotal(), { sub: false })}</span></div>
          <div class="sum-row"><span>Livraison</span><span>Calculée à l'étape suivante</span></div>
          <div class="sum-row total"><span>Total</span><span class="price">${money(cartTotal())}</span></div>
          <a class="btn block" href="#/commande" style="margin-top:16px">Passer la commande</a>
          <a class="btn ghost block" href="#/boutique" style="margin-top:10px">Continuer mes achats</a>
        </div>
      </div></div>`;
    $$("[data-rm]").forEach((b) => (b.onclick = () => { cart.splice(+b.dataset.rm, 1); saveCart(); pages.panier(); }));
    $$("[data-m]").forEach((b) => (b.onclick = () => { const i = cart[+b.dataset.m]; i.qty > 1 ? i.qty-- : cart.splice(+b.dataset.m, 1); saveCart(); pages.panier(); }));
    $$("[data-p]").forEach((b) => (b.onclick = () => { const i = cart[+b.dataset.p]; i.qty = Math.min(20, i.qty + 1); saveCart(); pages.panier(); }));
  };

  pages.commande = () => {
    if (!cart.length) return pages.panier();
    const saved = JSON.parse(localStorage.getItem("sir_client") || "{}");
    const st = { country: saved.country || "Sénégal", zone: "", payment: "" };
    app.innerHTML = `<div class="wrap page fade-in"><h1 style="font-size:clamp(2rem,5vw,3rem)">Finaliser ma commande</h1>
      <p class="muted">Pas besoin de créer de compte. Remplissez ces informations, nous vous confirmons tout par WhatsApp.</p>
      <form class="layout" id="form" novalidate>
        <div>
          <div class="box">
            <div class="step-title"><span class="n">1</span><h3>Vos coordonnées</h3></div>
            <div class="field"><label for="f_name">Nom complet</label><input type="text" id="f_name" autocomplete="name" value="${esc(saved.name || "")}" placeholder="Ex : Awa Diop" required></div>
            <div class="field"><label for="f_phone">Numéro WhatsApp / téléphone <small>(avec l'indicatif pays)</small></label><input type="tel" id="f_phone" autocomplete="tel" inputmode="tel" value="${esc(saved.phone || "")}" placeholder="Ex : +221 77 123 45 67" required></div>
            <div class="field"><label for="f_email">E-mail <small>(facultatif)</small></label><input type="email" id="f_email" autocomplete="email" value="${esc(saved.email || "")}" placeholder="vous@exemple.com"></div>
          </div>
          <div class="box">
            <div class="step-title"><span class="n">2</span><h3>Livraison</h3></div>
            <div class="field"><label for="f_country">Pays de livraison</label>
              <select class="input" id="f_country">${Object.keys(COUNTRIES).map((c) => `<option ${c === st.country ? "selected" : ""}>${esc(c)}</option>`).join("")}</select></div>
            <div class="radio-cards" id="zones"></div>
            <div id="addr" style="margin-top:16px">
              <div class="row2">
                <div class="field"><label for="f_city">Ville / Quartier</label><input type="text" id="f_city" autocomplete="address-level2" value="${esc(saved.city || "")}" placeholder="Ex : Dakar, Sacré-Cœur 3"></div>
                <div class="field"><label for="f_address">Adresse ou point de repère</label><input type="text" id="f_address" autocomplete="street-address" value="${esc(saved.address || "")}" placeholder="Ex : près de la pharmacie…"></div>
              </div>
            </div>
          </div>
          <div class="box">
            <div class="step-title"><span class="n">3</span><h3>Paiement</h3></div>
            <div class="radio-cards" id="pays"></div>
            <div class="field" style="margin-top:16px"><label for="f_notes">Un message pour nous ? <small>(facultatif)</small></label><textarea id="f_notes" placeholder="Date de l'événement, précision sur la tenue…"></textarea></div>
          </div>
        </div>
        <div class="box sticky">
          <h3>Ma commande</h3>
          ${cart.map((i) => `<div class="sum-row"><span>${i.qty} × ${esc(i.name)}<br><small>${i.fit === "Sur mesure" ? "Sur mesure" : esc(i.size)}${i.color ? " · " + esc(i.color) : ""}</small></span><span>${money(i.price * i.qty, { sub: false })}</span></div>`).join("")}
          <div class="sum-row"><span>Livraison</span><span id="s_fee">—</span></div>
          <div class="sum-row total"><span>Total à payer</span><span class="price" id="s_total"></span></div>
          <div class="err" id="ferr"></div>
          <button class="btn block" type="submit" id="submit" style="margin-top:16px">Valider ma commande</button>
          <p class="muted center" style="font-size:.85rem;margin:12px 0 0">Vous recevrez un numéro de commande pour suivre votre tenue.</p>
        </div>
      </form></div>`;

    function renderZones() {
      const allowed = ZONE_FOR[COUNTRIES[st.country] || "XX"];
      const zones = S.zones.filter((z) => allowed.includes(z.id));
      if (!zones.find((z) => z.id === st.zone)) st.zone = zones[0] ? zones[0].id : "";
      $("#zones").innerHTML = zones.map((z) => `<label class="rcard ${z.id === st.zone ? "on" : ""}"><input type="radio" name="zone" value="${esc(z.id)}" ${z.id === st.zone ? "checked" : ""}><span><b>${esc(z.label)}</b><small>Délai : ${esc(z.delay)}</small></span><span class="fee">${z.fee ? money(z.fee, { sub: false }) : "Gratuit"}</span></label>`).join("");
      $$("#zones input").forEach((i) => (i.onchange = () => { st.zone = i.value; renderZones(); }));
      $("#addr").hidden = st.zone === "boutique";
      renderPays();
    }
    function renderPays() {
      const zone = S.zones.find((z) => z.id === st.zone) || {};
      const local = COUNTRIES[st.country] === "SN";
      const pays = S.payments.filter((p) => (local || p.intl) && (!p.cod_only || zone.cod));
      if (!pays.find((p) => p.id === st.payment)) st.payment = pays[0] ? pays[0].id : "";
      $("#pays").innerHTML = pays.map((p) => `<label class="rcard ${p.id === st.payment ? "on" : ""}"><input type="radio" name="pay" value="${esc(p.id)}" ${p.id === st.payment ? "checked" : ""}><span><b>${esc(p.label)}</b><small>${esc(p.info)}</small></span></label>`).join("");
      $$("#pays input").forEach((i) => (i.onchange = () => { st.payment = i.value; renderPays(); }));
      const fee = zone.fee || 0;
      $("#s_fee").innerHTML = fee ? money(fee, { sub: false }) : "Gratuit";
      $("#s_total").innerHTML = money(cartTotal() + fee);
    }
    $("#f_country").onchange = (e) => { st.country = e.target.value; renderZones(); };
    renderZones();

    $("#form").onsubmit = async (e) => {
      e.preventDefault();
      const v = (id) => $("#" + id).value.trim();
      const err = $("#ferr");
      err.textContent = "";
      if (v("f_name").length < 2) { err.textContent = "Merci d'indiquer votre nom."; $("#f_name").focus(); return; }
      if (v("f_phone").replace(/\D/g, "").length < 8) { err.textContent = "Merci d'indiquer un numéro de téléphone valide."; $("#f_phone").focus(); return; }
      if (st.zone !== "boutique" && !v("f_city")) { err.textContent = "Merci d'indiquer votre ville ou quartier."; $("#f_city").focus(); return; }
      const client = { name: v("f_name"), phone: v("f_phone"), email: v("f_email"), country: st.country, city: v("f_city"), address: v("f_address") };
      localStorage.setItem("sir_client", JSON.stringify(client));
      const btn = $("#submit");
      btn.disabled = true; btn.textContent = "Envoi en cours…";
      try {
        const res = await api("/orders", {
          method: "POST",
          body: { ...client, zone: st.zone, payment: st.payment, notes: v("f_notes"), currency,
            items: cart.map((i) => ({ id: i.id, qty: i.qty, size: i.size, color: i.color, fit: i.fit, measurements: i.measurements })) },
        });
        res.client = client;
        sessionStorage.setItem("sir_last", JSON.stringify(res));
        cart = []; saveCart();
        location.hash = "#/merci/" + res.number;
      } catch (ex) {
        err.textContent = ex.message;
        btn.disabled = false; btn.textContent = "Valider ma commande";
      }
    };
  };

  pages.merci = (params, num) => {
    const o = JSON.parse(sessionStorage.getItem("sir_last") || "null");
    if (!o || o.number !== num) {
      app.innerHTML = `<div class="wrap page success"><div class="check">✓</div><h2>Commande ${esc(num)}</h2><p class="muted">Suivez l'avancement de votre commande à tout moment.</p><a class="btn" href="#/suivi">Suivre ma commande</a></div>`;
      return;
    }
    const lines = o.items.map((i) => `• ${i.qty} × ${i.name} (${i.fit === "Sur mesure" ? "sur mesure" : "taille " + (i.size || "unique")}${i.color ? ", " + i.color : ""})${Object.keys(i.measurements || {}).length ? "\n   Mesures : " + Object.entries(i.measurements).map(([k, v]) => k + " " + v).join(", ") : ""}`).join("\n");
    const msg = `Bonjour SIRAMINA, je viens de passer la commande *${o.number}*.\n\n${lines}\n\nLivraison : ${o.zone.label}${o.client.city ? " – " + o.client.city : ""}\nPaiement : ${o.payment.label}\n*Total : ${o.total.toLocaleString("fr-FR")} FCFA*\n\nNom : ${o.client.name}\nTél : ${o.client.phone}`;
    app.innerHTML = `<div class="wrap page success fade-in">
      <div class="check">✓</div>
      <h1 style="font-size:clamp(2rem,5vw,2.8rem)">Merci ${esc(o.client.name.split(" ")[0])} !</h1>
      <p class="muted">Votre commande est bien enregistrée. Notez votre numéro :</p>
      <div class="order-num">${esc(o.number)}</div>
      <a class="btn wa block" target="_blank" rel="noopener" href="${waLink(msg)}">${ICONS.wa} Envoyer ma commande sur WhatsApp</a>
      <p class="muted" style="font-size:.9rem;margin-top:10px">Recommandé : cela nous permet de vous confirmer plus vite.</p>
      <div class="paybox">
        <h3>Paiement : ${esc(o.payment.label)}</h3>
        <p>${esc(o.payment.info)}</p>
        <div class="sum-row"><span>Articles</span><span>${money(o.subtotal, { sub: false })}</span></div>
        <div class="sum-row"><span>Livraison (${esc(o.zone.label)})</span><span>${o.delivery_fee ? money(o.delivery_fee, { sub: false }) : "Gratuit"}</span></div>
        <div class="sum-row total"><span>Total</span><span class="price">${money(o.total)}</span></div>
        <p class="muted" style="font-size:.9rem;margin:12px 0 0">Indiquez le numéro <b>${esc(o.number)}</b> dans votre paiement.</p>
      </div>
      <div style="display:grid;gap:10px">
        <a class="btn ghost block" href="#/suivi?n=${encodeURIComponent(o.number)}">Suivre ma commande</a>
        <a class="btn ghost block" href="#/boutique">Retour à la boutique</a>
      </div>
    </div>`;
  };

  pages.suivi = (params) => {
    const saved = JSON.parse(localStorage.getItem("sir_client") || "{}");
    app.innerHTML = `<div class="wrap page" style="max-width:640px">
      <span class="eyebrow">Suivi</span><h1 style="font-size:clamp(2rem,5vw,3rem)">Où en est ma commande ?</h1>
      <form class="box" id="tf">
        <div class="field"><label for="t_num">Numéro de commande</label><input type="text" id="t_num" placeholder="Ex : SIR-2612001" value="${esc(params.get("n") || "")}" style="text-transform:uppercase"></div>
        <div class="field"><label for="t_phone">Votre numéro de téléphone</label><input type="tel" id="t_phone" inputmode="tel" placeholder="Celui utilisé pour la commande" value="${esc(saved.phone || "")}"></div>
        <button class="btn block">Voir ma commande</button>
        <div class="err" id="terr"></div>
      </form>
      <div id="tres"></div>
    </div>`;
    $("#tf").onsubmit = async (e) => {
      e.preventDefault();
      $("#terr").textContent = "";
      try {
        const o = await api(`/orders/track?number=${encodeURIComponent($("#t_num").value.trim())}&phone=${encodeURIComponent($("#t_phone").value)}`);
        const flow = o.statuses.filter((s) => s !== "Annulée");
        const cur = flow.indexOf(o.status);
        $("#tres").innerHTML = `<div class="box fade-in" style="margin-top:18px">
          <h3>Commande ${esc(o.number)}</h3>
          <p class="muted">Passée le ${new Date(o.created_at).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" })} · ${o.total.toLocaleString("fr-FR")} FCFA</p>
          ${o.status === "Annulée" ? '<p class="err">Cette commande a été annulée. Contactez-nous sur WhatsApp pour plus d\'informations.</p>' :
          `<ul class="timeline">${flow.map((s, i) => `<li class="${i < cur ? "done" : i === cur ? "done current" : ""}">${esc(s === "Nouvelle" ? "Commande reçue" : s)}</li>`).join("")}</ul>`}
          ${o.items.map((i) => `<div class="sum-row"><span>${i.qty} × ${esc(i.name)}</span><span>${esc(i.fit === "Sur mesure" ? "Sur mesure" : i.size)}</span></div>`).join("")}
          <a class="btn wa block" style="margin-top:16px" target="_blank" rel="noopener" href="${waLink("Bonjour SIRAMINA, j'ai une question sur ma commande " + o.number)}">${ICONS.wa} Une question sur ma commande</a>
        </div>`;
      } catch (ex) { $("#terr").textContent = ex.message; $("#tres").innerHTML = ""; }
    };
    if (params.get("n") && saved.phone) $("#tf").requestSubmit();
  };

  pages["sur-mesure"] = () => {
    app.innerHTML = `<div class="wrap page fade-in" style="max-width:900px">
      <span class="eyebrow">Sur mesure</span><h1 style="font-size:clamp(2rem,5vw,3rem)">Une tenue cousue pour vous</h1>
      <p class="muted">La plupart de nos tenues peuvent être confectionnées à vos mesures. Sur la fiche d'un article, choisissez « Sur mesure » et remplissez vos mesures. Vous ne savez pas les prendre ? Aucun problème : cochez « Je donnerai mes mesures plus tard », nous vous guiderons par WhatsApp, ou passez à l'atelier.</p>
      <div class="box"><h3>Comment bien prendre ses mesures</h3>
        <div class="steps3" style="margin-top:16px">
          <div><h3>Poitrine</h3><p>Passez le mètre ruban sous les bras, à l'endroit le plus fort de la poitrine.</p></div>
          <div><h3>Taille</h3><p>Mesurez autour du ventre, au niveau du nombril, sans serrer.</p></div>
          <div><h3>Hanches</h3><p>Pieds joints, mesurez à l'endroit le plus large des hanches.</p></div>
          <div><h3>Épaules</h3><p>D'une pointe d'épaule à l'autre, en passant par le haut du dos.</p></div>
          <div><h3>Manche</h3><p>De la pointe de l'épaule jusqu'au poignet, bras légèrement plié.</p></div>
          <div><h3>Longueurs</h3><p>Haut : de l'épaule jusqu'où doit tomber la tenue. Pantalon : de la taille à la cheville.</p></div>
        </div>
      </div>
      <div class="box"><h3>Guide des tailles standard (homme & femme)</h3>
        <div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;margin-top:10px;font-size:.95rem">
          <tr style="color:var(--bronze)"><th style="text-align:left;padding:8px">Taille</th><th>Poitrine (cm)</th><th>Taille (cm)</th><th>Hanches (cm)</th></tr>
          ${[["S", "86–92", "72–78", "90–96"], ["M", "93–100", "79–86", "97–104"], ["L", "101–108", "87–94", "105–112"], ["XL", "109–116", "95–102", "113–120"], ["XXL", "117–124", "103–110", "121–128"], ["3XL", "125–132", "111–118", "129–136"]].map((r) => `<tr style="border-top:1px solid var(--line)">${r.map((c, i) => `<td style="padding:10px 8px;${i ? "text-align:center" : ""}">${c}</td>`).join("")}</tr>`).join("")}
        </table></div>
      </div>
      <div style="display:grid;gap:12px;margin-top:20px">
        <a class="btn block" href="#/boutique">Choisir une tenue</a>
        <a class="btn wa block" target="_blank" rel="noopener" href="${waLink("Bonjour SIRAMINA, j'aimerais de l'aide pour prendre mes mesures.")}">${ICONS.wa} Être aidé(e) sur WhatsApp</a>
      </div>
    </div>`;
  };

  pages["comment-commander"] = () => {
    app.innerHTML = `<div class="wrap page fade-in" style="max-width:900px">
      <span class="eyebrow">Aide</span><h1 style="font-size:clamp(2rem,5vw,3rem)">Comment commander ?</h1>
      <div class="steps3">
        <div><h3>Choisissez votre tenue</h3><p>Allez dans « Boutique », touchez une tenue pour voir ses photos et vidéos.</p></div>
        <div><h3>Taille ou mesures</h3><p>Touchez votre taille, ou choisissez « Sur mesure ». Puis « Ajouter au panier ».</p></div>
        <div><h3>Vos informations</h3><p>Ouvrez le panier, touchez « Passer la commande », écrivez votre nom, votre téléphone et l'adresse.</p></div>
        <div><h3>Payez</h3><p>Choisissez Wave, Orange Money, paiement à la livraison ou transfert. Touchez « Valider ».</p></div>
        <div><h3>Confirmation</h3><p>Vous recevez un numéro de commande. Envoyez-le-nous sur WhatsApp en un clic.</p></div>
        <div><h3>Livraison</h3><p>Suivez l'avancement dans « Suivre ma commande ». Nous vous appelons avant la livraison.</p></div>
      </div>
      <div class="box" style="margin-top:24px"><h3>Vous préférez qu'on s'en occupe ?</h3><p class="muted">Envoyez-nous simplement la photo de la tenue sur WhatsApp, nous prenons la commande pour vous.</p>
        <a class="btn wa block" target="_blank" rel="noopener" href="${waLink("Bonjour SIRAMINA, je voudrais commander une tenue.")}">${ICONS.wa} Commander par WhatsApp</a></div>
    </div>`;
  };

  pages.contact = () => {
    app.innerHTML = `<div class="wrap page fade-in" style="max-width:760px">
      <span class="eyebrow">Contact</span><h1 style="font-size:clamp(2rem,5vw,3rem)">Parlons de votre tenue</h1>
      <div class="box">
        ${S.phones_display.map((p, i) => `<div class="sum-row" style="align-items:center;flex-wrap:wrap;gap:10px"><span style="font-size:1.2rem;color:var(--cream)">${esc(p)}</span>
          <span style="display:flex;gap:8px"><a class="btn small ghost" href="tel:${esc((S.whatsapp[i] || "").replace(/\s/g, ""))}">Appeler</a><a class="btn small wa" target="_blank" rel="noopener" href="${waLink("Bonjour SIRAMINA", i)}">WhatsApp</a></span></div>`).join("")}
        <p class="muted" style="margin-top:14px">${esc(S.address)}</p>
        <div class="socials">${socials()}</div>
      </div>
    </div>`;
  };

  function socials() {
    return [["facebook", "fb", "Facebook"], ["tiktok", "tt", "TikTok"], ["instagram", "ig", "Instagram"]]
      .filter(([k]) => S[k]).map(([k, ic, l]) => `<a href="${esc(S[k])}" target="_blank" rel="noopener" aria-label="${l}">${ICONS[ic]}</a>`).join("");
  }

  /* ------------------------------------------------------------ routeur */
  async function router() {
    const raw = location.hash.replace(/^#\/?/, "");
    const [pathPart, query] = raw.split("?");
    const [name, arg] = pathPart.split("/");
    const params = new URLSearchParams(query || "");
    const page = pages[name || "home"] || pages.home;
    $("#nav").classList.remove("open");
    $$("#nav a").forEach((a) => a.classList.toggle("active", a.getAttribute("href") === "#/" + (name || "")));
    window.scrollTo(0, 0);
    await page(params, arg && decodeURIComponent(arg));
  }

  async function init() {
    $("#year").textContent = new Date().getFullYear();
    $("#currency").value = currency;
    $("#currency").onchange = (e) => { currency = e.target.value; localStorage.setItem("sir_cur", currency); router(); };
    $("#menuBtn").onclick = () => $("#nav").classList.toggle("open");
    saveCart();
    try { S = await api("/settings"); } catch (e) {
      app.innerHTML = `<div class="wrap empty"><h2>Connexion impossible</h2><p class="muted">Vérifiez votre connexion internet puis rechargez la page.</p><button class="btn" onclick="location.reload()">Recharger</button></div>`;
      return;
    }
    $("#announce").textContent = S.announcement || "";
    $("#waFloat").href = waLink("Bonjour SIRAMINA, j'ai besoin d'aide pour commander.");
    $("#footerPhones").innerHTML = S.phones_display.map((p, i) => `<a href="${waLink("Bonjour SIRAMINA", i)}" target="_blank" rel="noopener">${esc(p)}</a>`).join("");
    $("#footerAddress").textContent = S.address;
    $("#footerSocials").innerHTML = socials();
    window.addEventListener("hashchange", router);
    router();
  }
  init();
})();
