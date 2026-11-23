// app.js : parcours en 4 étapes + appels à l'API du backend (server.py)
"use strict";

const API = "http://localhost:8765"; // adresse du backend
const $ = (s) => document.querySelector(s);
const KEY_MODELS = "incertitude.models"; // modèles cochés (localStorage)
const KEY_THEME = "incertitude.theme";

// Modèles préchargés, déjà « vérifiés »
const DEFAULTS = [
  { key: "groq:openai/gpt-oss-20b", provider: "groq", model: "openai/gpt-oss-20b", name: "gpt-oss-20b · Groq", verified: true },
  { key: "openrouter:openai/gpt-oss-20b", provider: "openrouter", model: "openai/gpt-oss-20b", name: "gpt-oss-20b · OpenRouter", verified: true },
];
const state = { step: 1, models: [], selected: new Set(), configLoaded: false };

// ---------- Outils ----------

/** Rôle : crée un élément DOM avec classe et texte (textContent : jamais de HTML brut). */
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

/** Rôle : pause asynchrone (intervalle entre deux requêtes). */
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** Rôle : lit une valeur JSON du localStorage (null s'il est indisponible). */
function readStore(key) {
  try { return JSON.parse(localStorage.getItem(key)); } catch { return null; }
}

/** Rôle : écrit une valeur JSON dans le localStorage (ignoré s'il est indisponible). */
function writeStore(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* navigation privée, quota... */ }
}

/** Rôle : appelle le backend (GET, ou POST si body) et renvoie le JSON.
 *  Lève une Error avec un message lisible (champ "error" du serveur). */
async function api(path, body) {
  const opts = { signal: AbortSignal.timeout(90000) };
  if (body) Object.assign(opts, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  let res;
  try { res = await fetch(API + path, opts); } catch { throw new Error("Serveur injoignable ou trop lent (python server.py est-il lancé ?)"); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Erreur ${res.status}`);
  return data;
}

/** Rôle : affiche du texte de modèle en Markdown, nettoyé par DOMPurify.
 *  Si marked ou DOMPurify ne sont pas chargés : texte brut (jamais d'innerHTML non nettoyé). */
function renderMarkdown(node, text) {
  if (!window.marked || !window.DOMPurify) { node.textContent = text; return; }
  const html = marked.parse(text, { async: false });
  node.innerHTML = DOMPurify.sanitize(html, { ALLOWED_TAGS: ["p", "br", "strong", "em", "code", "pre", "ul", "ol", "li", "a", "blockquote"], ALLOWED_ATTR: ["href"] });
  node.querySelectorAll("a").forEach((a) => { a.target = "_blank"; a.rel = "noopener noreferrer"; });
}

// ---------- Titre qui s'adapte au contexte ----------

// Phrase d'accroche selon l'étape en cours
const TAGLINES = {
  1: "Par où on commence ?",
  2: "On vérifie que tout est branché.",
  3: "Quel modèle passe sur le grill ?",
  4: "Posez votre question, on compte les réponses.",
};

/** Rôle : salutation selon l'heure de l'ordinateur. */
function greeting() {
  const h = new Date().getHours();
  if (h >= 5 && h < 12) return "Bonjour.";
  if (h >= 12 && h < 18) return "Bon après-midi.";
  if (h >= 18 && h < 23) return "Bonsoir.";
  return "Encore debout ?";
}

/** Rôle : phrase d'accroche selon le score de cohérence obtenu (après une analyse). */
function verdict(score) {
  if (score >= 80) return "Plutôt constant, ce modèle.";
  if (score >= 50) return "Il hésite un peu.";
  return "Il change d'avis à chaque fois.";
}

/** Rôle : met à jour le titre : salutation (heure) + phrase d'accroche (étape, ou verdict si fourni). */
function setTagline(text) {
  $("#hello").textContent = greeting();
  $("#tagline").textContent = text || TAGLINES[state.step];
}

// ---------- Navigation et thème ----------

/** Rôle : affiche l'étape n (1 à 4), met à jour l'indicateur et charge ce qu'elle exige. */
function showStep(n) {
  state.step = Math.min(4, Math.max(1, n));
  document.querySelectorAll("[data-step]").forEach((s) => { s.hidden = +s.dataset.step !== state.step; });
  document.querySelectorAll("#stepper li").forEach((li, i) => {
    if (i + 1 === state.step) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
  });
  setTagline();
  if (state.step === 2 && !state.configLoaded) loadConfig();
  if (state.step === 4) fillModelSelect();
}

/** Rôle : applique le thème "dark" ou "light" et le mémorise. */
function setTheme(t) {
  document.documentElement.dataset.theme = t;
  writeStore(KEY_THEME, t);
}

// ---------- Étape 2 : connexions ----------

const BADGES = {
  not_tested: ["NON TESTÉ", ""], connected: ["CONNECTÉ", "ok"], missing_key: ["CLÉ MANQUANTE", "err"],
  invalid_key: ["CLÉ REFUSÉE", "err"], error: ["ERREUR", "err"],
};

/** Rôle : dessine une carte par fournisseur (nom, modèle, badge d'état, message d'erreur). */
function renderProviders(list) {
  const box = $("#providers");
  box.replaceChildren();
  for (const p of list) {
    const [label, cls] = BADGES[p.status] || BADGES.error;
    const card = el("div", "card");
    card.append(el("b", null, p.name), el("small", null, p.model), el("i", "badge " + cls, label));
    if (p.status !== "not_tested" && p.status !== "connected") card.append(el("small", null, p.message));
    box.append(card);
  }
}

/** Rôle : GET /api/config, affiche les fournisseurs (badge NON TESTÉ sans appel réseau). */
async function loadConfig() {
  try {
    renderProviders((await api("/api/config")).providers);
    state.configLoaded = true;
  } catch (e) { $("#cfg-msg").textContent = e.message; }
}

/** Rôle : GET /api/config/test, teste vraiment les clés (badge NON TESTÉ -> CONNECTÉ). */
async function testConnections() {
  const btn = $("#test");
  btn.disabled = true; btn.textContent = "Tests en cours…"; $("#cfg-msg").textContent = "";
  try {
    const { providers } = await api("/api/config/test");
    renderProviders(providers);
    $("#cfg-msg").textContent = providers.some((p) => p.status === "connected") ? "Connexions vérifiées." : "Aucune connexion valide : vérifiez le .env.";
  } catch (e) { $("#cfg-msg").textContent = e.message; }
  btn.disabled = false; btn.textContent = "Tester les connexions";
}

// ---------- Étape 3 : catalogue ----------

/** Rôle : enregistre les modèles cochés dans le localStorage. */
function persist() {
  writeStore(KEY_MODELS, state.models.filter((m) => state.selected.has(m.key)));
}

/** Rôle : met à jour le compteur « x sélectionné(s) · y disponible(s) ». */
function renderCount() {
  $("#count").textContent = `${state.selected.size} sélectionné(s) · ${state.models.length} disponible(s)`;
}

/** Rôle : dessine la liste filtrée (recherche par nom, fournisseur ou identifiant) avec cases à cocher. */
function renderCatalogue() {
  const q = $("#search").value.trim().toLowerCase();
  const ul = $("#catalogue");
  ul.replaceChildren();
  for (const m of state.models.filter((x) => `${x.name} ${x.model} ${x.provider}`.toLowerCase().includes(q))) {
    const cb = document.createElement("input");
    cb.type = "checkbox"; cb.checked = state.selected.has(m.key);
    cb.onchange = () => { cb.checked ? state.selected.add(m.key) : state.selected.delete(m.key); persist(); renderCount(); };
    const label = el("label");
    label.append(cb, el("span", null, m.name), el("small", null, m.model));
    const rm = el("button", "small", "Supprimer");
    rm.type = "button";
    rm.onclick = () => { state.models = state.models.filter((x) => x.key !== m.key); state.selected.delete(m.key); persist(); renderCatalogue(); };
    const li = el("li", "row");
    li.append(label, el("i", "badge " + (m.verified ? "ok" : ""), m.verified ? "VÉRIFIÉ" : "À TESTER"), rm);
    ul.append(li);
  }
  renderCount();
}

/** Rôle : GET /api/models et ajoute les modèles du catalogue OpenRouter (à tester). */
async function loadCatalogue() {
  const btn = $("#load");
  btn.disabled = true;
  try {
    const data = await api("/api/models");
    const known = new Set(state.models.map((m) => m.key));
    for (const m of data.models || data) {
      const id = m.id || m.model, key = "openrouter:" + id;
      if (id && !known.has(key)) state.models.push({ key, provider: "openrouter", model: id, name: m.name || id, verified: false });
    }
    renderCatalogue();
    $("#count").textContent += ` (${state.models.length} modèles)`;
  } catch (e) { $("#count").textContent = e.message; }
  btn.disabled = false;
}

// ---------- Étape 4 : analyse ----------

/** Rôle : remplit le menu « Modèle » avec les modèles cochés à l'étape 3. */
function fillModelSelect() {
  const sel = $("#model");
  sel.replaceChildren();
  for (const m of state.models.filter((x) => state.selected.has(x.key))) {
    const o = el("option", null, m.name); o.value = m.key; sel.append(o);
  }
}

/** Rôle : dessine une réponse (étiquette « Réponse n » + texte en Markdown sûr). */
function renderAnswer(n, text) {
  const box = el("div", "answer");
  const body = el("div");
  renderMarkdown(body, text);
  box.append(el("small", null, `Réponse ${n}`), body);
  return box;
}

/** Rôle : dessine une carte de score (gros pourcentage + « x/y réponses dans le groupe majoritaire »). */
function scoreCard(title, d, accent) {
  const c = el("div", "card" + (accent ? " accent" : ""));
  c.append(el("small", "eyebrow", title));
  if (!d || d.available === false) { c.append(el("p", null, "Avis indisponible")); return c; }
  c.append(el("b", "big", `${Math.round(d.score)} %`), el("small", null, `${d.majority}/${d.total} réponses dans le groupe majoritaire`));
  return c;
}

/** Rôle : affiche scores, groupes et lecture complémentaire renvoyés par /api/analyze. */
function renderResults(r, answers) {
  const out = $("#results");
  out.replaceChildren();
  setTagline(verdict(r.local.score));
  const scores = el("div", "grid");
  scores.append(scoreCard("Confiance sémantique", r.local, true), scoreCard("Vérification IA", r.ai, false));
  out.append(scores, el("i", "badge " + (r.local.status === "complet" ? "ok" : "err"), r.local.status.toUpperCase()));
  const used = new Set(); // évite d'attribuer deux fois le même numéro à deux réponses identiques
  r.groups.forEach((g, gi) => {
    const card = el("div", "card");
    card.append(el("b", null, `Groupe ${gi + 1} · ${g.length} ${g.length > 1 ? "réponses" : "réponse"}`));
    for (const item of g) {
      let n, text;
      if (typeof item === "string") { const i = answers.findIndex((a, k) => a === item && !used.has(k)); used.add(i); n = i < 0 ? "?" : i + 1; text = item; }
      else { n = item.n ?? item.numero ?? "?"; text = item.text ?? item.texte ?? ""; }
      card.append(renderAnswer(n, text));
    }
    out.append(card);
  });
  const note = el("div", "card");
  note.append(el("b", null, "Lecture complémentaire"));
  if (r.ai && r.ai.available) { const p = el("div"); renderMarkdown(p, r.ai.text); note.append(p); }
  else note.append(el("p", null, "Avis indisponible : les scores restent valables."));
  out.append(note);
}

/** Rôle : lance l'analyse. N requêtes une par une (pause entre deux, arrêt au 1er échec,
 *  réponses déjà reçues conservées), puis POST /api/analyze. */
async function runAnalysis() {
  const question = $("#question").value.trim();
  const out = $("#results"), prog = $("#progress"), btn = $("#run");
  out.replaceChildren(); prog.textContent = "";
  if (!question) { prog.textContent = "Saisissez une question."; return; }
  const m = state.models.find((x) => x.key === $("#model").value);
  if (!m) { prog.textContent = "Sélectionnez un modèle à l'étape 3."; return; }
  const n = +$("#n").value, gap = +$("#gap").value;
  btn.disabled = true;
  const answers = [];
  let error = null;
  for (let i = 0; i < n; i++) {
    if (i > 0) await sleep(gap * 1000);
    try {
      const d = await api("/api/chat", { question, provider: m.provider, model: m.model });
      answers.push(d.answer ?? d.text ?? "");
      prog.textContent = `Requêtes effectuées : ${answers.length}/${n}`;
    } catch (e) { error = e.message; break; }
  }
  if (error) prog.textContent = `${error} (${answers.length}/${n} appels réussis)`;
  try {
    if (answers.length < 2) throw new Error("Données insuffisantes pour l'analyse.");
    renderResults(await api("/api/analyze", { question, answers, requested: n }), answers);
    if (!error) prog.textContent = "Analyse terminée.";
  } catch (e) {
    prog.textContent += ` ${e.message}`;
    answers.forEach((a, i) => out.append(renderAnswer(i + 1, a))); // les réponses reçues restent affichées
  }
  btn.disabled = false;
}

// ---------- Démarrage ----------

/** Rôle : initialise thème, modèles mémorisés, écouteurs d'événements et première étape. */
function init() {
  setTheme(readStore(KEY_THEME) || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"));
  const saved = readStore(KEY_MODELS);
  state.models = [...DEFAULTS];
  for (const m of Array.isArray(saved) ? saved : []) if (!state.models.some((x) => x.key === m.key)) state.models.push(m);
  state.selected = new Set(Array.isArray(saved) ? saved.map((m) => m.key) : [DEFAULTS[0].key]);
  $("#theme").onclick = () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  document.querySelectorAll("[data-nav]").forEach((b) => { b.onclick = () => showStep(state.step + +b.dataset.nav); });
  $("#test").onclick = testConnections;
  $("#load").onclick = loadCatalogue;
  $("#search").oninput = renderCatalogue;
  $("#run").onclick = runAnalysis;
  renderCatalogue();
  showStep(1);
}

document.addEventListener("DOMContentLoaded", init);