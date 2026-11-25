const $ = (selector) => document.querySelector(selector);
let config = {};

async function api(url, options = {}) {
  const response = await fetch(url, { headers: { "Content-Type": "application/json" }, ...options });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Erreur HTTP ${response.status}`);
  return data;
}

function providerModel() {
  return $("#provider").value === "groq" ? config.groqModel : config.openrouterDefaultModel;
}

function updateDefaultModel() {
  if (!$("#model").value || $("#model").dataset.auto === "true") {
    $("#model").value = providerModel() || "";
    $("#model").dataset.auto = "true";
  }
}

function normalize(text) {
  return new Set(text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/[^\p{L}\p{N}\s]/gu, " ").split(/\s+/).filter((word) => word.length > 2));
}

const stopWords = new Set("alors au aux avec ce ceci cela ces dans de des du elle en es est et eu il ils je la le les leur lui ma mais me mes mon même ne nos notre nous on ou par pas pour que quel quelle quelles quels qui se ses son sont sur ta te tes ton tu un une vos votre vous y".split(" "));

function terms(text) {
  return [...normalize(text)].filter((word) => !stopWords.has(word));
}

function similarity(first, second, documents) {
  const firstTerms = terms(first);
  const secondTerms = terms(second);
  const vocabulary = new Set([...firstTerms, ...secondTerms]);
  const vector = (document) => vocabularyLookup(document, vocabulary, documents);
  const firstVector = vector(firstTerms);
  const secondVector = vector(secondTerms);
  const product = firstVector.reduce((sum, value, index) => sum + value * secondVector[index], 0);
  const firstNorm = Math.sqrt(firstVector.reduce((sum, value) => sum + value ** 2, 0));
  const secondNorm = Math.sqrt(secondVector.reduce((sum, value) => sum + value ** 2, 0));
  return firstNorm && secondNorm ? product / (firstNorm * secondNorm) : 0;
}

function vocabularyLookup(document, vocabulary, documents) {
  const occurrences = new Set(document);
  return [...vocabulary].map((word) => {
    const termFrequency = document.filter((item) => item === word).length / Math.max(1, document.length);
    const documentFrequency = documents.filter((item) => terms(item).includes(word)).length;
    const inverseDocumentFrequency = Math.log((documents.length + 1) / (documentFrequency + 1)) + 1;
    return occurrences.has(word) ? termFrequency * inverseDocumentFrequency : 0;
  });
}

function groupsOf(responses) {
  const groups = [];
  responses.forEach((answer, index) => {
    let group = groups.find((candidate) => similarity(candidate.answers[0], answer, responses) >= .35);
    if (!group) { group = { answers: [], numbers: [] }; groups.push(group); }
    group.answers.push(answer); group.numbers.push(index + 1);
  });
  return groups;
}

function renderResults(responses) {
  const groups = groupsOf(responses);
  const majority = Math.max(...groups.map((group) => group.answers.length));
  $("#score").textContent = `Cohérence locale : ${Math.round(majority / responses.length * 100)} % (${majority}/${responses.length} dans le groupe majoritaire).`;
  $("#responses").innerHTML = groups.map((group, index) =>
    `<article><strong>Groupe ${index + 1}</strong>${group.answers.map((answer, answerIndex) =>
      `<div class="response"><small>Réponse ${group.numbers[answerIndex]}</small><br>${escapeHtml(answer)}</div>`).join("")}</article>`).join("");
  $("#result").hidden = false;
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;"
  }[character]));
}

async function runAnalysis(event) {
  event.preventDefault();
  const count = Number($("#count").value);
  const delay = Number($("#interval").value) * 1000;
  const responses = [];
  $("#run-button").disabled = true;
  $("#result").hidden = true;
  try {
    for (let index = 0; index < count; index += 1) {
      $("#status").textContent = `Questions effectuées : ${index}/${count}`;
      const result = await api("/api/chat", {
        method: "POST",
        body: JSON.stringify({
          provider: $("#provider").value, model: $("#model").value.trim(),
          message: $("#question").value.trim(), temperature: Number($("#temperature").value)
        })
      });
      responses.push(result.answer);
      if (index < count - 1) await new Promise((resolve) => setTimeout(resolve, delay));
    }
    $("#status").textContent = "Regroupement des réponses…";
    renderResults(responses);
    $("#status").textContent = "Analyse terminée.";
  } catch (error) {
    if (responses.length) renderResults(responses);
    $("#status").textContent = responses.length ? `Erreur après ${responses.length}/${count} : ${error.message}` : error.message;
  } finally { $("#run-button").disabled = false; }
}

$("#temperature").addEventListener("input", () => { $("#temperature-value").value = $("#temperature").value; $("#temperature-value").textContent = $("#temperature").value; });
$("#provider").addEventListener("change", updateDefaultModel);
$("#model").addEventListener("input", () => { $("#model").dataset.auto = "false"; });
$("#form").addEventListener("submit", runAnalysis);
$("#test-button").addEventListener("click", async () => {
  $("#test-button").disabled = true; $("#connection-status").textContent = "Test en cours…";
  try {
    await api("/api/chat", { method: "POST", body: JSON.stringify({
      provider: $("#provider").value, model: $("#model").value.trim(),
      message: "Réponds uniquement : connexion vérifiée.", temperature: .2
    }) });
    $("#connection-status").textContent = "Connexion vérifiée.";
  } catch (error) { $("#connection-status").textContent = error.message; }
  finally { $("#test-button").disabled = false; }
});
$("#catalog-button").addEventListener("click", async () => {
  $("#catalog-button").disabled = true; $("#connection-status").textContent = "Catalogue en cours de chargement…";
  try {
    const data = await api("/api/models");
    $("#models").innerHTML = data.models.map((model) => `<option value="${escapeHtml(model.id)}">${escapeHtml(model.name)}</option>`).join("");
    $("#model-select").innerHTML = data.models.map((model) => `<option value="${escapeHtml(model.id)}">${escapeHtml(model.name)} · ${escapeHtml(model.id)}</option>`).join("");
    $("#catalog").hidden = false;
    $("#connection-status").textContent = `${data.models.length} modèles chargés. Saisissez ou sélectionnez celui de votre choix.`;
  } catch (error) { $("#connection-status").textContent = error.message; }
  finally { $("#catalog-button").disabled = false; }
});
$("#model-select").addEventListener("change", () => {
  $("#model").value = $("#model-select").value;
  $("#model").dataset.auto = "false";
});

async function init() {
  try {
    config = await api("/api/config");
    updateDefaultModel();
    $("#connection-status").textContent = `Groq : ${config.providers.groq ? "clé configurée" : "clé absente"} · OpenRouter : ${config.providers.openrouter ? "clé configurée" : "clé absente"}`;
    if (config.providers.openrouter) $("#catalog-button").click();
  } catch (error) { $("#connection-status").textContent = error.message; }
}
init();
