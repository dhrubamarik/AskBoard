import { ApiError, request } from "../common/api.js";
import { showToast } from "../common/toast.js";

const datasetList = document.getElementById("dataset-list");
const datasetEmpty = document.getElementById("dataset-empty");
const mainView = document.getElementById("main-view");
const uploadTrigger = document.getElementById("upload-trigger");
const uploadInput = document.getElementById("upload-input");
const uploadOverlay = document.getElementById("upload-overlay");
const uploadStatus = document.getElementById("upload-status");

let currentDatasetId = null;
let currentTab = "health"; // "health" or "glossary"

function escapeHtml(unsafe) {
  if (unsafe === null || unsafe === undefined) return "";
  return String(unsafe)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function renderEmptyState() {
  window.dispatchEvent(new CustomEvent("dataset-deselected"));
  mainView.innerHTML = `
    <section class="app-empty" aria-labelledby="app-empty-title">
      <h1 id="app-empty-title">Upload a dataset to begin</h1>
      <p>Upload a CSV or Excel file to see the health report and start asking questions.</p>
    </section>
  `;
}

async function fetchDatasets() {
  try {
    const datasets = await request("GET", "/api/datasets");
    datasetList.innerHTML = "";
    
    if (datasets.length === 0) {
      datasetEmpty.hidden = false;
      datasetList.appendChild(datasetEmpty);
      return;
    }
    
    datasetEmpty.hidden = true;
    datasets.forEach((ds) => {
      const item = document.createElement("div");
      item.className = "app-dataset-item";
      if (ds.id === currentDatasetId) item.classList.add("active");
      
      const nameSpan = document.createElement("span");
      nameSpan.className = "app-dataset-name";
      nameSpan.textContent = ds.name;
      
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "app-dataset-delete";
      delBtn.textContent = "Delete";
      
      item.appendChild(nameSpan);
      item.appendChild(delBtn);

      item.addEventListener("click", (e) => {
        if (e.target === delBtn) return;
        if (currentDatasetId !== ds.id) {
          currentTab = "health";
        }
        currentDatasetId = ds.id;
        loadDatasetView();
        fetchDatasets();
        window.dispatchEvent(new CustomEvent("dataset-selected", { detail: { id: ds.id } }));
      });

      delBtn.addEventListener("click", () => {
        deleteDataset(ds.id);
      });

      datasetList.appendChild(item);
    });
  } catch (error) {
    showToast("Could not load datasets.", "error");
  }
}

function renderTabs() {
  return `
    <div class="app-tabs">
      <button class="app-tab ${currentTab === "health" ? "active" : ""}" data-tab="health">Health Report</button>
      <button class="app-tab ${currentTab === "glossary" ? "active" : ""}" data-tab="glossary">Glossary</button>
    </div>
  `;
}

function bindTabs() {
  const tabs = mainView.querySelectorAll(".app-tab");
  tabs.forEach(tab => {
    tab.addEventListener("click", (e) => {
      currentTab = e.target.dataset.tab;
      loadDatasetView();
    });
  });
}

async function loadDatasetView() {
  if (!currentDatasetId) return;

  mainView.innerHTML = `<p class="ui-muted">Loading...</p>`;
  
  try {
    if (currentTab === "health") {
      await renderHealthReport();
    } else {
      await renderGlossary();
    }
    bindTabs();
  } catch (error) {
    mainView.innerHTML = `<p class="ui-alert ui-alert--danger">Failed to load view.</p>`;
  }
}

async function renderHealthReport() {
  const h = await request("GET", `/api/datasets/${currentDatasetId}/health`);
  
  let html = renderTabs();
  html += `
    <div class="app-health-header">
      <h1>Data health report</h1>
    </div>
    <div class="app-health-grid">
      <div class="app-health-card">
        <span class="app-health-card-label">Rows</span>
        <span class="app-health-card-value">${h.row_count.toLocaleString()}</span>
      </div>
      <div class="app-health-card">
        <span class="app-health-card-label">Columns</span>
        <span class="app-health-card-value">${h.column_count}</span>
      </div>
      <div class="app-health-card">
        <span class="app-health-card-label">Duplicate rows</span>
        <span class="app-health-card-value">${h.duplicate_count.toLocaleString()}</span>
      </div>
    </div>
  `;

  if (h.fixes.length > 0) {
    html += `
      <div class="app-health-section">
        <h2>Automatic fixes applied</h2>
        <ul class="app-health-list">
          ${h.fixes.map(f => `<li>${escapeHtml(f)}</li>`).join("")}
        </ul>
      </div>
    `;
  }

  if (h.warnings.length > 0) {
    html += `
      <div class="app-health-section">
        <h2>Warnings</h2>
        <ul class="app-health-list">
          ${h.warnings.map(w => `<li>${escapeHtml(w)}</li>`).join("")}
        </ul>
      </div>
    `;
  }

  html += `
    <div class="app-health-section">
      <h2>Columns</h2>
      <div class="app-health-table-container">
        <table class="app-health-table">
          <thead>
            <tr>
              <th>Column</th>
              <th>Type</th>
              <th>Missing</th>
              <th>Unique</th>
              <th>Examples</th>
            </tr>
          </thead>
          <tbody>
  `;

  h.columns.forEach(c => {
    const examplesText = c.examples.length > 0 ? c.examples.join(", ") : "None";
    html += `
      <tr>
        <td>${escapeHtml(c.label)}</td>
        <td>${escapeHtml(c.type)}</td>
        <td>${c.missing_count}</td>
        <td>${c.unique_count}</td>
        <td class="ui-muted">${escapeHtml(examplesText)}</td>
      </tr>
    `;
  });

  html += `</tbody></table></div></div>`;
  mainView.innerHTML = html;
}

async function renderGlossary() {
  const terms = await request("GET", `/api/glossary/${currentDatasetId}`);
  
  let html = renderTabs();
  html += `
    <div class="app-health-header">
      <h1>Business Glossary</h1>
    </div>
    <p class="ui-muted" style="margin-bottom: var(--space-4);">
      Add business terms so AskBoard understands your organization's language. For example, define "income" as "revenue".
    </p>
    
    <form class="app-glossary-form" id="glossary-form">
      <div class="ui-field">
        <label class="ui-label" for="gloss-term">Term</label>
        <input class="ui-input" type="text" id="gloss-term" required placeholder="e.g. income">
      </div>
      <div class="ui-field">
        <label class="ui-label" for="gloss-def">Definition</label>
        <input class="ui-input" type="text" id="gloss-def" required placeholder="e.g. Total revenue from sales">
      </div>
      <div style="padding-top: 24px;">
        <button class="ui-button ui-button--primary" type="submit">Add Term</button>
      </div>
    </form>
    <div class="app-glossary-list" id="glossary-list">
  `;

  if (terms.length === 0) {
    html += `<p class="ui-muted">No glossary terms yet.</p>`;
  } else {
    terms.forEach(t => {
      html += `
        <div class="app-glossary-item">
          <div>
            <div class="app-glossary-term">${escapeHtml(t.term)}</div>
            <div class="app-glossary-def">${escapeHtml(t.definition)}</div>
          </div>
          <button class="app-dataset-delete" data-delete-term="${t.id}">Delete</button>
        </div>
      `;
    });
  }
  html += `</div>`;
  mainView.innerHTML = html;

  // Bind Add Form
  const form = document.getElementById("glossary-form");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const term = document.getElementById("gloss-term").value.trim();
    const definition = document.getElementById("gloss-def").value.trim();
    if (!term || !definition) return;

    try {
      await request("POST", "/api/glossary", {
        dataset_id: currentDatasetId,
        term: term,
        definition: definition
      });
      showToast("Term added.");
      loadDatasetView();
    } catch (error) {
      showToast("Could not add term.", "error");
    }
  });

  // Bind Delete Buttons
  mainView.querySelectorAll("[data-delete-term]").forEach(btn => {
    btn.addEventListener("click", async (e) => {
      const id = e.target.dataset.deleteTerm;
      try {
        await request("DELETE", `/api/glossary/${id}`);
        showToast("Term deleted.");
        loadDatasetView();
      } catch (error) {
        showToast("Could not delete term.", "error");
      }
    });
  });
}

async function deleteDataset(id) {
  if (!confirm("Are you sure you want to delete this dataset?")) return;
  try {
    await request("DELETE", `/api/datasets/${id}`);
    showToast("Dataset deleted.");
    if (currentDatasetId === id) {
      currentDatasetId = null;
      renderEmptyState();
    }
    fetchDatasets();
  } catch (error) {
    showToast("Could not delete dataset.", "error");
  }
}

async function handleUpload(file) {
  if (!file) return;
  
  const formData = new FormData();
  formData.append("file", file);

  uploadOverlay.hidden = false;
  uploadStatus.textContent = "Uploading and analyzing data. This may take a moment.";

  try {
    const response = await fetch("/api/datasets", {
      method: "POST",
      body: formData,
    });

    const data = await response.json();
    
    if (!response.ok) {
      throw new Error(data.error?.message || "Upload failed");
    }

    showToast("Dataset uploaded successfully.");
    currentDatasetId = data.id;
    currentTab = "health";
    await fetchDatasets();
    await loadDatasetView();
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    uploadOverlay.hidden = true;
    uploadInput.value = "";
  }
}

export function initDatasets() {
  renderEmptyState();
  fetchDatasets();

  uploadTrigger.addEventListener("click", () => uploadInput.click());
  
  uploadInput.addEventListener("change", (e) => {
    if (e.target.files.length > 0) {
      handleUpload(e.target.files[0]);
    }
  });
}

export function setActiveDataset(id) {
  currentDatasetId = id;
  fetchDatasets();
}