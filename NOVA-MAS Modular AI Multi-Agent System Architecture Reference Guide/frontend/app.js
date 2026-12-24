const form = document.querySelector("#chat-form");
const input = document.querySelector("#message-input");
const sendButton = document.querySelector("#send-button");
const welcome = document.querySelector("#welcome");
const conversation = document.querySelector("#conversation");
const connectionLabel = document.querySelector("#connection-label");
const toast = document.querySelector("#toast");
const recentLabel = document.querySelector("#recent-label");
const recentConversation = document.querySelector("#recent-conversation");

const storageKey = "nova-mas-chat";
let conversationId = localStorage.getItem(`${storageKey}-id`);
let recentPrompt = localStorage.getItem(`${storageKey}-prompt`);
let toastTimeout;

function showToast(message) {
  toast.textContent = message;
  toast.classList.add("visible");
  clearTimeout(toastTimeout);
  toastTimeout = setTimeout(() => toast.classList.remove("visible"), 4500);
}

function setRecentPrompt(prompt) {
  recentPrompt = prompt;
  if (prompt) {
    recentLabel.hidden = true;
    recentConversation.hidden = false;
    recentConversation.textContent = prompt;
  } else {
    recentLabel.hidden = false;
    recentConversation.hidden = true;
    recentConversation.textContent = "";
  }
}

function addMessage(role, content, agentName) {
  welcome.hidden = true;
  conversation.hidden = false;
  const message = document.createElement("article");
  message.className = `message ${role}`;

  const avatar = document.createElement("div");
  avatar.className = "message-avatar";
  avatar.textContent = role === "user" ? "JD" : "N";
  avatar.setAttribute("aria-hidden", "true");

  const wrapper = document.createElement("div");
  wrapper.className = "message-content";
  const meta = document.createElement("p");
  meta.className = "message-meta";
  meta.textContent = role === "user" ? "You" : agentName || "NOVA";
  const body = document.createElement("div");
  body.className = "message-body";
  body.textContent = content;
  wrapper.append(meta, body);
  message.append(avatar, wrapper);
  conversation.append(message);
  conversation.scrollTop = conversation.scrollHeight;
  return message;
}

function showTyping() {
  const message = addMessage("assistant", "", "NOVA is thinking");
  const body = message.querySelector(".message-body");
  body.innerHTML = '<div class="typing" aria-label="NOVA is thinking"><span></span><span></span><span></span></div>';
  return message;
}

function autoResize() {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 150)}px`;
}

async function submitMessage(rawText) {
  const query = rawText.trim();
  if (!query || sendButton.disabled) return;

  addMessage("user", query);
  setRecentPrompt(query);
  localStorage.setItem(`${storageKey}-prompt`, query);
  input.value = "";
  autoResize();
  sendButton.disabled = true;
  connectionLabel.textContent = "Agents working";
  const typing = showTyping();

  try {
    const response = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, conversation_id: conversationId }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = typeof data.detail === "string" ? data.detail : "NOVA couldn't process that request.";
      throw new Error(detail);
    }

    conversationId = data.conversation_id;
    localStorage.setItem(`${storageKey}-id`, conversationId);
    typing.remove();
    addMessage("assistant", data.answer, `${data.agent[0].toUpperCase()}${data.agent.slice(1)} agent`);
    connectionLabel.textContent = "System ready";
  } catch (error) {
    typing.remove();
    addMessage("assistant error", error.message || "Unable to reach NOVA. Check that the backend is running.", "Something went wrong");
    connectionLabel.textContent = "Connection issue";
  } finally {
    sendButton.disabled = false;
    input.focus();
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  submitMessage(input.value);
});

input.addEventListener("input", autoResize);
input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    form.requestSubmit();
  }
});

document.querySelectorAll("[data-prompt]").forEach((button) => {
  button.addEventListener("click", () => {
    input.value = button.dataset.prompt;
    autoResize();
    input.focus();
    if (!input.value.endsWith(": ")) input.setSelectionRange(input.value.length, input.value.length);
  });
});

document.querySelector("#new-chat").addEventListener("click", () => {
  conversationId = null;
  localStorage.removeItem(`${storageKey}-id`);
  localStorage.removeItem(`${storageKey}-prompt`);
  conversation.replaceChildren();
  conversation.hidden = true;
  welcome.hidden = false;
  setRecentPrompt(null);
  connectionLabel.textContent = "System ready";
  input.value = "";
  autoResize();
  input.focus();
});

recentConversation.addEventListener("click", () => {
  input.value = recentPrompt || "";
  autoResize();
  form.requestSubmit();
});

document.querySelector("#theme-toggle").addEventListener("click", () => {
  document.body.classList.toggle("dark");
  localStorage.setItem("nova-mas-theme", document.body.classList.contains("dark") ? "dark" : "light");
});

document.querySelector("#agents-link").addEventListener("click", (event) => {
  event.preventDefault();
  showToast("The agent directory is coming soon. Chat already routes between research and coding agents.");
});

if (localStorage.getItem("nova-mas-theme") === "dark") document.body.classList.add("dark");
setRecentPrompt(recentPrompt);
