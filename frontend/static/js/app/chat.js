import { request } from "../common/api.js";
import { showToast } from "../common/toast.js";
import { renderChart } from "./charts.js";

let currentDatasetId = null;
let currentConversationId = null;
let askedQuestions = new Set();
let cachedSuggestions = null;
let chartCounter = 0;

const questionForm = document.getElementById("question-form");
const questionInput = document.getElementById("question-input");
const askBtn = document.getElementById("ask-btn");
const questionNote = document.getElementById("question-note");
const mainView = document.getElementById("main-view");

window.addEventListener("dataset-selected", (e) => {
  currentDatasetId = e.detail.id;
  currentConversationId = null;
  askedQuestions = new Set();
  cachedSuggestions = null;
  questionInput.disabled = false;
  askBtn.disabled = false;
  questionNote.textContent = "";
});

window.addEventListener("dataset-deselected", () => {
  currentDatasetId = null;
  currentConversationId = null;
  askedQuestions = new Set();
  cachedSuggestions = null;
  questionInput.disabled = true;
  askBtn.disabled = true;
  questionNote.textContent = "Questions are disabled until a dataset is available.";
});

function escapeHtml(unsafe) {
  if (unsafe === null || unsafe === undefined) return "";
  return String(unsafe)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function renderChatView() {
  mainView.innerHTML = `
    <div class="app-chat-container" id="chat-container">
      <div class="app-chat-messages" id="chat-messages"></div>
    </div>
  `;
}

function addMessage(role, text, plan = null, sql = null) {
  const container = document.getElementById("chat-messages");
  if (!container) return;

  const msgDiv = document.createElement("div");
  msgDiv.className = `app-chat-message app-chat-message--${role}`;

  let html = `<div class="app-chat-bubble">${escapeHtml(text)}</div>`;

  if (plan || sql) {
    html += `
      <details class="app-chat-details">
        <summary>How this was calculated</summary>
        <div class="app-chat-details-content">
          ${plan ? `<pre>${escapeHtml(JSON.stringify(plan, null, 2))}</pre>` : ""}
          ${sql ? `<pre>${escapeHtml(sql)}</pre>` : ""}
        </div>
      </details>
    `;
  }

  msgDiv.innerHTML = html;
  container.appendChild(msgDiv);
  container.scrollTop = container.scrollHeight;
}

function addProgress() {
  const container = document.getElementById("chat-messages");
  const id = "progress-" + Date.now();
  const div = document.createElement("div");
  div.id = id;
  div.className = "app-chat-progress";
  div.innerHTML = `
    <div class="app-chat-progress-step" data-step="understanding">Understanding question</div>
    <div class="app-chat-progress-step" data-step="finding_columns">Finding columns</div>
    <div class="app-chat-progress-step" data-step="running_query">Running query</div>
    <div class="app-chat-progress-step" data-step="building_charts">Building results</div>
  `;
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
  return id;
}

function updateProgress(id, step) {
  const container = document.getElementById(id);
  if (!container) return;
  const steps = container.querySelectorAll(".app-chat-progress-step");
  let found = false;
  steps.forEach((s) => {
    if (found) {
      s.classList.remove("active", "done");
    } else if (s.dataset.step === step) {
      s.classList.add("active");
      found = true;
    } else {
      s.classList.remove("active");
      s.classList.add("done");
    }
  });
}

function removeProgress(id) {
  const el = document.getElementById(id);
  if (el) el.remove();
}

function renderResult(dashboard, options = {}) {
  document.querySelectorAll(".app-chat-suggestions").forEach((n) => n.remove());

  const container = document.getElementById("chat-messages");
  if (!container) return;

  const msgDiv = document.createElement("div");
  msgDiv.className = "app-chat-message app-chat-message--assistant";

  let html = `<div class="app-chat-bubble">${escapeHtml(
    dashboard.summary || "Here are the results."
  )}</div>`;

  if (dashboard.charts && dashboard.charts.length > 0) {
    dashboard.charts.forEach((chart) => {
      chartCounter += 1;
      const chartId = `chart-${chartCounter}`;
      html += `
        <div class="app-chart-card">
          <div class="app-chart-title">${escapeHtml(chart.title || "Result")}</div>
          <div class="app-chart-canvas" id="${chartId}"></div>
          ${
            chart.takeaway
              ? `<div class="app-chart-takeaway">${escapeHtml(chart.takeaway)}</div>`
              : ""
          }
        </div>
      `;
      setTimeout(() => renderChart(chartId, chart), 10);
    });
  }

  if (dashboard.meta) {
    html += `
      <details class="app-chat-details">
        <summary>How this was calculated</summary>
        <div class="app-chat-details-content">
          <pre>${escapeHtml(JSON.stringify(dashboard.meta.plan, null, 2))}</pre>
          <pre>${escapeHtml(dashboard.meta.sql)}</pre>
        </div>
      </details>
    `;
  }

  msgDiv.innerHTML = html;
  container.appendChild(msgDiv);

  if (window.AskBoardInsights) {
    window.AskBoardInsights.render(msgDiv, dashboard);
  }

  container.scrollTop = container.scrollHeight;

  if (options.withSuggestions !== false) {
    renderSuggestions();
  }
}

async function loadSuggestions() {
  if (cachedSuggestions) return cachedSuggestions;
  if (!currentDatasetId) return [];
  try {
    const res = await request(
      "GET",
      `/api/datasets/${currentDatasetId}/suggestions`
    );
    cachedSuggestions = Array.isArray(res && res.suggestions) ? res.suggestions : [];
  } catch (err) {
    cachedSuggestions = [];
  }
  return cachedSuggestions;
}

async function renderSuggestions() {
  document.querySelectorAll(".app-chat-suggestions").forEach((n) => n.remove());
  if (!currentDatasetId) return;

  const all = await loadSuggestions();
  const remaining = all
    .filter((q) => !askedQuestions.has(String(q).trim()))
    .slice(0, 4);

  if (!remaining.length) return;

  const container = document.getElementById("chat-messages");
  if (!container) return;

  const div = document.createElement("div");
  div.className = "app-chat-suggestions";

  remaining.forEach((text) => {
    const chip = document.createElement("button");
    chip.className = "app-chat-chip";
    chip.type = "button";
    chip.textContent = String(text);
    chip.addEventListener("click", () => {
      questionInput.value = String(text);
      questionForm.dispatchEvent(
        new Event("submit", { cancelable: true, bubbles: true })
      );
    });
    div.appendChild(chip);
  });

  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

function addHistoryMessage(message) {
  if (!message) return;
  if (message.role === "user") {
    addMessage("user", message.text || "");
    return;
  }
  if (message.dashboard) {
    renderResult(message.dashboard, { withSuggestions: false });
    return;
  }
  addMessage("assistant", message.text || "", message.plan, message.sql);
}

export function getActiveConversationId() {
  return currentConversationId;
}

export async function openConversation(conversationId, datasetId) {
  currentDatasetId = datasetId;
  currentConversationId = conversationId;
  askedQuestions = new Set();
  cachedSuggestions = null;

  questionInput.disabled = false;
  askBtn.disabled = false;
  questionNote.textContent = "";

  renderChatView();
  const container = document.getElementById("chat-messages");

  let messages = [];
  try {
    const data = await request("GET", `/api/conversations/${conversationId}`);
    messages = Array.isArray(data.messages) ? data.messages : [];
  } catch (error) {
    if (container) {
      container.innerHTML =
        '<p class="ui-alert ui-alert--danger">Could not load this chat.</p>';
    }
    showToast("Could not load this chat.", "error");
    return;
  }

  messages.forEach((message) => {
    if (message.role === "user") {
      askedQuestions.add(String(message.text || "").trim());
    }
  });

  if (!messages.length && container) {
    container.innerHTML = '<p class="ui-muted">No messages in this chat yet.</p>';
  }

  messages.forEach(addHistoryMessage);

  if (container) container.scrollTop = container.scrollHeight;
  renderSuggestions();

  window.dispatchEvent(
    new CustomEvent("conversation-opened", {
      detail: { conversationId, datasetId },
    })
  );
}

export function startNewConversation() {
  currentConversationId = null;
  askedQuestions = new Set();
  cachedSuggestions = null;

  renderChatView();
  const container = document.getElementById("chat-messages");
  if (container) {
    container.innerHTML = '<p class="ui-muted">Ask a question to begin.</p>';
  }

  if (!questionInput.disabled) {
    questionInput.focus();
  }

  window.dispatchEvent(
    new CustomEvent("conversation-opened", {
      detail: { conversationId: null, datasetId: currentDatasetId },
    })
  );
}

export function initChat() {
  questionForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const question = questionInput.value.trim();
    if (!question || !currentDatasetId) return;

    askedQuestions.add(question);
    questionInput.value = "";
    askBtn.disabled = true;
    questionInput.disabled = true;

    if (!currentConversationId) {
      renderChatView();
    }

    addMessage("user", question);
    const progressId = addProgress();

    try {
      if (!currentConversationId) {
        const convRes = await request(
          "POST",
          `/api/conversations?dataset_id=${currentDatasetId}`
        );
        currentConversationId = convRes.id;
        window.dispatchEvent(
          new CustomEvent("conversation-created", {
            detail: {
              conversationId: currentConversationId,
              datasetId: currentDatasetId,
              question,
            },
          })
        );
      }

      const response = await fetch(
        `/api/conversations/${currentConversationId}/ask`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question }),
        }
      );

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split("\n");
        buffer = lines.pop();

        for (const line of lines) {
          if (!line.trim()) continue;
          const data = JSON.parse(line);

          if (data.step) {
            updateProgress(progressId, data.step);
          } else if (data.status === "ok") {
            removeProgress(progressId);
            renderResult(data.dashboard);
          } else if (data.status === "refused" || data.status === "error") {
            removeProgress(progressId);
            addMessage("assistant", data.message);
          }
        }
      }
    } catch (error) {
      removeProgress(progressId);
      addMessage("assistant", "An error occurred while processing your question.");
      showToast("Query failed.", "error");
    } finally {
      askBtn.disabled = false;
      questionInput.disabled = false;
      questionInput.focus();
    }
  });
}