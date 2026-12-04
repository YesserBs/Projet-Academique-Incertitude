"use strict";

const MODEL_STORAGE_KEY = "incertitude.models";
const THEME_STORAGE_KEY = "incertitude.theme";
const PROVIDERS = [
  { id: "groq", name: "Groq", modelField: "groqModel" },
  { id: "openrouter", name: "OpenRouter", modelField: "openrouterDefaultModel" },
];
const TAGLINES = {
  1: "Mais est-elle fiable ?",
  2: "Vérifions les connexions.",
  3: "Choisissons un modèle.",
  4: "Lançons une analyse.",
};
const state = {
  step: 1,
  config: null,
  models: [],
  providers: {},
};

const $ = (selector) => document.querySelector(selector);
const sleep = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

async function api(path, body) {
  const options = { signal: AbortSignal.timeout(90000) };
  if (body !== undefined) {
    options.method = "POST";
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(path, options);
  } catch (error) {
    if (error.name === "TimeoutError") {
      throw new Error("Le serveur a mis trop longtemps à répondre.");
    }
    throw new Error("Serveur injoignable. Vérifiez que `python server.py` est lancé.");
  }

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.error || `Erreur HTTP ${response.status}`);
  }
  return payload;
}

function readStorage(key) {
  try {
    return JSON.parse(localStorage.getItem(key));
  } catch {
    return null;
  }
}

function writeStorage(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    $("#config-status").textContent = "Le navigateur ne permet pas de mémoriser les préférences.";
  }
}

function modelKey(provider, model) {
  return `${provider}:${model}`;
}

function persistModels() {
  writeStorage(MODEL_STORAGE_KEY, state.models);
}

function addModel(provider, model, name, selected = false) {
  if (!model) return;
  const key = modelKey(provider, model);
  const existing = state.models.find((item) => item.key === key);
  if (existing) {
    existing.name = name || existing.name;
    return;
  }
  state.models.push({ key, provider, model, name: name || model, selected, verified: false });
}

function loadSavedModels() {
  const saved = readStorage(MODEL_STORAGE_KEY);
  if (!Array.isArray(saved)) return;
  for (const item of saved) {
    if (
      !item
      || !PROVIDERS.some((provider) => provider.id === item.provider)
      || typeof item.model !== "string"
      || !item.model.trim()
    ) continue;
    addModel(item.provider, item.model, item.name, Boolean(item.selected));
    const restored = state.models.find((model) => model.key === modelKey(item.provider, item.model));
    restored.verified = Boolean(item.verified);
  }
}

function greeting() {
  const hour = new Date().getHours();
  if (hour >= 5 && hour < 12) return "Bonjour.";
  if (hour >= 12 && hour < 18) return "Bon après-midi.";
  if (hour >= 18 && hour < 23) return "Bonsoir.";
  return "Bonne nuit.";
}

function setTagline(text = TAGLINES[state.step]) {
  $("#hello").textContent = greeting();
  $("#tagline").textContent = text;
}

function showStep(step) {
  state.step = Math.max(1, Math.min(4, step));
  document.querySelectorAll(".step-panel").forEach((panel) => {
    const active = Number(panel.dataset.step) === state.step;
    panel.hidden = !active;
    panel.classList.toggle("active", active);
  });
  document.querySelectorAll(".stepper-item").forEach((item) => {
    const active = Number(item.dataset.stepTarget) === state.step;
    item.classList.toggle("active", active);
    if (active) item.setAttribute("aria-current", "step");
    else item.removeAttribute("aria-current");
  });
  setTagline();
  if (state.step === 2 && !state.config) loadConfig();
  if (state.step === 3) renderModels();
  if (state.step === 4) fillAnalysisModels();
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  writeStorage(THEME_STORAGE_KEY, theme);
  $("#theme-button").setAttribute(
    "aria-label",
    theme === "light" ? "Activer le thème sombre" : "Activer le thème clair",
  );
}

function renderProviders() {
  const container = $("#provider-list");
  container.replaceChildren();

  for (const provider of PROVIDERS) {
    const info = state.providers[provider.id] || { status: "not_tested" };
    const card = document.createElement("article");
    card.className = "provider-card";
    const header = document.createElement("div");
    header.className = "provider-head";
    const name = document.createElement("strong");
    name.textContent = provider.name;
    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = info.label || "NON TESTÉ";
    if (info.status === "connected") badge.classList.add("ok");
    if (info.status === "error" || info.status === "missing_key") badge.classList.add("error");
    header.append(name, badge);
    const description = document.createElement("p");
    const model = state.config?.[provider.modelField] || "Modèle par défaut";
    description.textContent = `${model}${info.message ? ` · ${info.message}` : ""}`;
    card.append(header, description);
    container.append(card);
  }
}

function setProviderStatus(provider, status, message = "") {
  const labels = {
    not_tested: "NON TESTÉ",
    missing_key: "CLÉ MANQUANTE",
    connected: "CONNECTÉ",
    error: "ERREUR",
  };
  state.providers[provider] = { status, label: labels[status], message };
  renderProviders();
}

async function loadConfig() {
  $("#config-status").textContent = "Connexion au serveur…";
  try {
    state.config = await api("/api/config");
    for (const provider of PROVIDERS) {
      const configured = Boolean(state.config.providers?.[provider.id]);
      setProviderStatus(
        provider.id,
        configured ? "not_tested" : "missing_key",
        configured ? "" : "Clé API non configurée",
      );
      const model = state.config[provider.modelField];
      addModel(provider.id, model, `${model} · ${provider.name}`, provider.id === "groq");
    }
    if (!state.models.some((model) => model.selected)) {
      state.models[0].selected = true;
    }
    persistModels();
    renderModels();
    $("#config-status").textContent = "Serveur connecté";
  } catch (error) {
    $("#config-status").textContent = error.message;
    for (const provider of PROVIDERS) {
      setProviderStatus(provider.id, "error", "Configuration indisponible");
    }
  }
}

async function testConnections() {
  const button = $("#test-all-button");
  button.disabled = true;
  $("#setup-status").textContent = "Tests en cours…";
  let successes = 0;
  const failures = [];

  try {
    if (!state.config) await loadConfig();
    for (const provider of PROVIDERS) {
      if (!state.config) {
        failures.push(`${provider.name} : configuration indisponible`);
        continue;
      }
      if (!state.config.providers?.[provider.id]) {
        setProviderStatus(provider.id, "missing_key", "Ajoutez sa clé dans .env");
        failures.push(`${provider.name} : clé manquante`);
        continue;
      }

      const model = state.config[provider.modelField];
      try {
        await api("/api/chat", {
          provider: provider.id,
          model,
          message: "Réponds uniquement par : connexion vérifiée.",
        });
        setProviderStatus(provider.id, "connected");
        const savedModel = state.models.find(
          (item) => item.key === modelKey(provider.id, model),
        );
        if (savedModel) savedModel.verified = true;
        successes += 1;
      } catch (error) {
        const status = error.message.includes("a refusé la clé") ? "missing_key" : "error";
        setProviderStatus(provider.id, status, error.message);
        failures.push(`${provider.name} : ${error.message}`);
      }
    }
    persistModels();
    renderModels();
    $("#setup-status").textContent = failures.length
      ? `${successes} connexion(s) vérifiée(s). ${failures.join(" · ")}`
      : "Connexions vérifiées.";
  } finally {
    button.disabled = false;
  }
}

function renderModels() {
  const query = $("#model-search").value.trim().toLowerCase();
  const container = $("#model-list");
  const visible = state.models.filter((model) =>
    `${model.name} ${model.model} ${model.provider}`.toLowerCase().includes(query),
  );
  container.replaceChildren();

  if (!visible.length) {
    const empty = document.createElement("p");
    empty.className = "muted";
    empty.textContent = state.models.length
      ? "Aucun modèle ne correspond à la recherche."
      : "Aucun modèle disponible. Configurez un fournisseur ou chargez le catalogue OpenRouter.";
    container.append(empty);
  }

  for (const model of visible) {
    const card = document.createElement("article");
    card.className = "model-card";
    const label = document.createElement("label");
    label.className = "model-info";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = model.selected;
    checkbox.setAttribute("aria-label", `Sélectionner ${model.name}`);
    checkbox.addEventListener("change", () => {
      model.selected = checkbox.checked;
      persistModels();
      renderCount();
      fillAnalysisModels();
    });
    const details = document.createElement("span");
    const name = document.createElement("strong");
    name.textContent = model.name;
    const identity = document.createElement("span");
    identity.className = "model-id";
    identity.textContent = `${model.provider} · ${model.model}`;
    details.append(name, identity);
    label.append(checkbox, details);

    const actions = document.createElement("div");
    actions.className = "model-actions";
    const badge = document.createElement("span");
    badge.className = `badge${model.verified ? " ok" : ""}`;
    badge.textContent = model.verified ? "VÉRIFIÉ" : "À TESTER";
    const remove = document.createElement("button");
    remove.className = "btn";
    remove.type = "button";
    remove.textContent = "Supprimer";
    remove.setAttribute("aria-label", `Supprimer ${model.name}`);
    remove.addEventListener("click", () => {
      state.models = state.models.filter((item) => item.key !== model.key);
      persistModels();
      renderModels();
      fillAnalysisModels();
    });
    actions.append(badge, remove);
    card.append(label, actions);
    container.append(card);
  }
  renderCount();
  fillAnalysisModels();
}

function renderCount() {
  const selectedCount = state.models.filter((model) => model.selected).length;
  $("#model-count").textContent =
    `${selectedCount} sélectionné(s) · ${state.models.length} disponible(s)`;
}

function fillAnalysisModels() {
  const select = $("#analysis-model");
  if (!select) return;
  const previous = select.value;
  select.replaceChildren();
  const selected = state.models.filter((model) => model.selected);
  if (!selected.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "Aucun modèle sélectionné";
    select.append(option);
    return;
  }

  for (const model of selected) {
    const option = document.createElement("option");
    option.value = model.key;
    option.textContent = `${model.name} · ${model.provider}`;
    select.append(option);
  }
  if (selected.some((model) => model.key === previous)) select.value = previous;
}

async function loadCatalog() {
  const button = $("#load-catalog-button");
  button.disabled = true;
  $("#catalog-status").textContent = "Chargement du catalogue…";
  try {
    const { models } = await api("/api/models");
    for (const model of models) {
      addModel("openrouter", model.id, model.name, false);
    }
    persistModels();
    renderModels();
    $("#catalog-status").textContent = `${models.length} modèles chargés.`;
  } catch (error) {
    $("#catalog-status").textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

function renderMetric(title, value, detail, primary = false) {
  const card = document.createElement("article");
  card.className = `metric-card${primary ? " metric-card-primary" : ""}`;
  const label = document.createElement("span");
  label.className = "metric-label";
  label.textContent = title;
  const amount = document.createElement("strong");
  amount.className = value === null ? "metric-text" : "metric-value";
  amount.textContent = value === null ? "Indisponible" : `${value}%`;
  const help = document.createElement("span");
  help.className = "metric-help";
  help.textContent = detail;
  card.append(label, amount, help);
  return card;
}

function aiMajority(analysis, total) {
  const match = String(analysis).trim().match(/^(?:```(?:text)?\s*)?(?:\*\*)?(\d{1,2})(?:\*\*)?(?:\s*(?:\r?\n|$))/i);
  if (!match) return null;
  const majority = Number(match[1]);
  return majority >= 1 && majority <= total ? majority : null;
}

function renderResults(responses, grouping, analysis) {
  const output = $("#analysis-result");
  output.replaceChildren();
  output.hidden = false;

  const scoreGrid = document.createElement("div");
  scoreGrid.className = "metrics";
  const localScore = grouping.confidence;
  const majority = grouping.majority_count;
  scoreGrid.append(
    renderMetric(
      "Cohérence lexicale (Jaccard)",
      localScore,
      `${majority}/${responses.length} réponses dans le groupe majoritaire`,
      true,
    ),
  );

  const aiCount = analysis ? aiMajority(analysis, responses.length) : null;
  scoreGrid.append(
    renderMetric(
      "Vérification IA",
      aiCount === null ? null : Math.round((aiCount / responses.length) * 100),
      aiCount === null
        ? "Aucun pourcentage exploitable"
        : `${aiCount}/${responses.length} réponses selon Groq`,
    ),
  );
  output.append(scoreGrid);

  const groups = document.createElement("div");
  groups.className = "result-grid";
  for (const group of grouping.groups) {
    const card = document.createElement("article");
    card.className = "result-card";
    const heading = document.createElement("h3");
    const count = group.response_indices.length;
    heading.textContent = `${group.title} · ${count} réponse${count > 1 ? "s" : ""}`;
    card.append(heading);
    for (const index of group.response_indices) {
      const response = document.createElement("div");
      response.className = "response";
      const number = document.createElement("small");
      number.textContent = `Réponse ${index}`;
      const text = document.createElement("p");
      text.textContent = responses[index - 1];
      response.append(number, text);
      card.append(response);
    }
    groups.append(card);
  }
  output.append(groups);

  const heading = document.createElement("h3");
  heading.textContent = "Lecture complémentaire";
  const note = document.createElement("div");
  note.className = "audit";
  note.textContent = analysis
    ? analysis.replace(/^(?:```(?:text)?\s*)?(?:\*\*)?\d{1,2}(?:\*\*)?(?:\s*(?:\r?\n|$))/i, "").trim()
      || "L'analyse de Groq n'a pas fourni de commentaire."
    : "Avis complémentaire indisponible. Le score local reste affiché.";
  output.append(heading, note);

  if (localScore >= 80) setTagline("Les réponses sont cohérentes.");
  else if (localScore >= 50) setTagline("La cohérence est partielle.");
  else setTagline("Les réponses varient.");
}

function renderPartialResponses(responses) {
  const output = $("#analysis-result");
  output.replaceChildren();
  output.hidden = false;
  for (const [index, answer] of responses.entries()) {
    const response = document.createElement("div");
    response.className = "response";
    const number = document.createElement("small");
    number.textContent = `Réponse ${index + 1}`;
    const text = document.createElement("p");
    text.textContent = answer;
    response.append(number, text);
    output.append(response);
  }
}

async function runAnalysis(event) {
  event.preventDefault();
  const question = $("#question").value.trim();
  const model = state.models.find((item) => item.key === $("#analysis-model").value);
  if (!question) {
    $("#run-status").textContent = "Saisissez une question avant de lancer l'analyse.";
    $("#question").focus();
    return;
  }
  if (!model) {
    $("#run-status").textContent = "Sélectionnez un modèle à l'étape précédente.";
    return;
  }

  const count = Number($("#run-count").value);
  const interval = Number($("#run-interval").value) * 1000;
  const button = $("#run-button");
  const responses = [];
  let requestError = "";
  button.disabled = true;

  try {
    for (let index = 0; index < count; index += 1) {
      $("#run-status").textContent = `Requêtes effectuées : ${responses.length}/${count}`;
      try {
        const result = await api("/api/chat", {
          provider: model.provider,
          model: model.model,
          message: question,
        });
        if (typeof result.answer !== "string" || !result.answer.trim()) {
          throw new Error("Le fournisseur a renvoyé une réponse vide.");
        }
        responses.push(result.answer);
        $("#run-status").textContent = `Requêtes effectuées : ${responses.length}/${count}`;
      } catch (error) {
        requestError = error.message;
        break;
      }
      if (index < count - 1) await sleep(interval);
    }

    if (!responses.length) {
      $("#run-status").textContent =
        `Aucune réponse obtenue : ${requestError || "vérifiez la configuration du fournisseur."}`;
      return;
    }

    let grouping;
    try {
      grouping = await api("/api/group", { responses });
    } catch (error) {
      renderPartialResponses(responses);
      $("#run-status").textContent =
        `Regroupement impossible : ${error.message}${requestError ? ` · Erreur après ${responses.length}/${count} requêtes : ${requestError}` : ""}`;
      return;
    }

    let analysis = "";
    let analysisError = "";
    try {
      const result = await api("/api/analyze", { responses });
      analysis = result.analysis;
    } catch (error) {
      analysisError = error.message;
    }

    renderResults(responses, grouping, analysis);
    if (requestError) {
      $("#run-status").textContent =
        `Erreur après ${responses.length}/${count} requêtes : ${requestError}`;
    } else if (analysisError) {
      $("#run-status").textContent =
        `Analyse locale terminée. Lecture complémentaire indisponible : ${analysisError}`;
    } else {
      $("#run-status").textContent = "Analyse terminée.";
    }
  } finally {
    button.disabled = false;
  }
}

function init() {
  const savedTheme = readStorage(THEME_STORAGE_KEY);
  const preferredTheme = window.matchMedia("(prefers-color-scheme: light)").matches
    ? "light"
    : "dark";
  setTheme(savedTheme === "light" || savedTheme === "dark" ? savedTheme : preferredTheme);
  loadSavedModels();

  document.querySelectorAll("[data-step-target]").forEach((button) => {
    button.addEventListener("click", () => showStep(Number(button.dataset.stepTarget)));
  });
  document.querySelectorAll(".next-step").forEach((button) => {
    button.addEventListener("click", () => showStep(state.step + 1));
  });
  document.querySelectorAll(".previous-step").forEach((button) => {
    button.addEventListener("click", () => showStep(state.step - 1));
  });
  $("#theme-button").addEventListener("click", () => {
    setTheme(document.documentElement.dataset.theme === "light" ? "dark" : "light");
  });
  $("#test-all-button").addEventListener("click", testConnections);
  $("#load-catalog-button").addEventListener("click", loadCatalog);
  $("#model-search").addEventListener("input", renderModels);
  $("#analysis-form").addEventListener("submit", runAnalysis);

  setTagline();
  renderModels();
  loadConfig();
}

document.addEventListener("DOMContentLoaded", init);
