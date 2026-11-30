import { request } from "../common/api.js";
import { showToast } from "../common/toast.js";
import {
  getActiveConversationId,
  openConversation,
  startNewConversation,
} from "./chat.js";
import { setActiveDataset } from "./datasets.js";

const listElement = document.getElementById("conversation-list");
const newChatButton = document.getElementById("new-chat");

const GROUP_ORDER = ["Today", "Yesterday", "Earlier"];

function groupLabel(iso) {
  if (!iso) return "Earlier";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "Earlier";

  const now = new Date();
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const startYesterday = new Date(startToday);
  startYesterday.setDate(startToday.getDate() - 1);

  if (date >= startToday) return "Today";
  if (date >= startYesterday) return "Yesterday";
  return "Earlier";
}

async function renameChat(conv) {
  const next = window.prompt("Rename this chat", conv.title || "");
  if (next === null) return;

  const title = next.trim();
  if (!title) {
    showToast("Enter a title.", "error");
    return;
  }

  try {
    await request("PATCH", `/api/conversations/${conv.id}`, { title });
    showToast("Chat renamed.");
    refresh();
  } catch (error) {
    showToast("Could not rename this chat.", "error");
  }
}

async function deleteChat(conv) {
  const label = conv.title || "this chat";
  if (!window.confirm(`Delete "${label}"? This cannot be undone.`)) return;

  try {
    await request("DELETE", `/api/conversations/${conv.id}`);
    showToast("Chat deleted.");
    if (getActiveConversationId() === conv.id) {
      startNewConversation();
    }
    refresh();
  } catch (error) {
    showToast("Could not delete this chat.", "error");
  }
}

function renderItem(conv, activeId) {
  const item = document.createElement("div");
  item.className = "app-conversation-item";
  if (conv.id === activeId) item.classList.add("is-active");
  item.tabIndex = 0;
  item.setAttribute("role", "button");

  const title = document.createElement("span");
  title.className = "app-conversation-title";
  title.textContent = conv.title || "Untitled chat";

  const actions = document.createElement("div");
  actions.className = "app-conversation-actions";

  const renameButton = document.createElement("button");
  renameButton.type = "button";
  renameButton.className = "app-conversation-action";
  renameButton.textContent = "Rename";
  renameButton.addEventListener("click", (event) => {
    event.stopPropagation();
    renameChat(conv);
  });

  const deleteButton = document.createElement("button");
  deleteButton.type = "button";
  deleteButton.className = "app-conversation-action";
  deleteButton.textContent = "Delete";
  deleteButton.addEventListener("click", (event) => {
    event.stopPropagation();
    deleteChat(conv);
  });

  actions.appendChild(renameButton);
  actions.appendChild(deleteButton);
  item.appendChild(title);
  item.appendChild(actions);

  const open = async () => {
    setActiveDataset(conv.dataset_id);
    await openConversation(conv.id, conv.dataset_id);
  };

  item.addEventListener("click", open);
  item.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      open();
    }
  });

  return item;
}

async function refresh() {
  if (!listElement) return;

  let conversations = [];
  try {
    conversations = await request("GET", "/api/conversations");
  } catch (error) {
    listElement.innerHTML =
      '<p class="app-sidebar-empty">Could not load chats.</p>';
    return;
  }

  listElement.innerHTML = "";

  if (!Array.isArray(conversations) || conversations.length === 0) {
    listElement.innerHTML = '<p class="app-sidebar-empty">No chats yet.</p>';
    return;
  }

  const groups = new Map();
  conversations.forEach((conv) => {
    const label = groupLabel(conv.created_at);
    if (!groups.has(label)) groups.set(label, []);
    groups.get(label).push(conv);
  });

  const activeId = getActiveConversationId();

  GROUP_ORDER.forEach((label) => {
    const items = groups.get(label);
    if (!items || items.length === 0) return;

    const heading = document.createElement("p");
    heading.className = "app-conversation-group-title";
    heading.textContent = label;
    listElement.appendChild(heading);

    items.forEach((conv) => {
      listElement.appendChild(renderItem(conv, activeId));
    });
  });
}

export function initHistory() {
  if (newChatButton) {
    newChatButton.addEventListener("click", () => {
      startNewConversation();
      refresh();
    });
  }

  window.addEventListener("conversation-created", refresh);
  window.addEventListener("conversation-opened", refresh);

  refresh();
}