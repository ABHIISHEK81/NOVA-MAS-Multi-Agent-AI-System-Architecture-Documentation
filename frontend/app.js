const authScreen = document.querySelector("#auth-screen");
const profileScreen = document.querySelector("#profile-screen");
const appShell = document.querySelector("#app-shell");
const authMessage = document.querySelector("#auth-message");
const authTitle = document.querySelector("#auth-title");
const authDescription = document.querySelector("#auth-description");
const signInModeButton = document.querySelector("#sign-in-mode");
const signUpModeButton = document.querySelector("#sign-up-mode");
const emailCodeRequestForm = document.querySelector("#email-code-request");
const emailCodeVerifyForm = document.querySelector("#email-code-verify");
const profileMessage = document.querySelector("#profile-message");
const profileForm = document.querySelector("#profile-form");
const profileBackground = document.querySelector("#profile-background");
const professionLabel = document.querySelector("#profession-label");
const professionInput = document.querySelector("#profile-profession");
const goalInput = document.querySelector("#profile-goal");
const form = document.querySelector("#chat-form");
const input = document.querySelector("#message-input");
const sendButton = document.querySelector("#send-button");
const welcome = document.querySelector("#welcome");
const conversation = document.querySelector("#conversation");
const connectionLabel = document.querySelector("#connection-label");
const toast = document.querySelector("#toast");
const recentLabel = document.querySelector("#recent-label");
const recentConversation = document.querySelector("#recent-conversation");
const buildModeToggle = document.querySelector("#build-mode-toggle");

const storageKey = "nova-mas-chat";
let conversationId = localStorage.getItem(`${storageKey}-id`);
let recentPrompt = localStorage.getItem(`${storageKey}-prompt`);
let toastTimeout;
let currentUser = null;
let buildMode = false;
let authMode = "signin";

function showToast(message) {
  toast.textContent = message;
  toast.classList.add("visible");
  clearTimeout(toastTimeout);
  toastTimeout = setTimeout(() => toast.classList.remove("visible"), 4500);
}

function showMessage(element, message, isError = false) {
  element.textContent = message;
  element.classList.toggle("error-text", isError);
}

function setAuthMode(mode) {
  authMode = mode;
  const creatingAccount = mode === "signup";
  signInModeButton.classList.toggle("active", !creatingAccount);
  signUpModeButton.classList.toggle("active", creatingAccount);
  signInModeButton.setAttribute("aria-pressed", String(!creatingAccount));
  signUpModeButton.setAttribute("aria-pressed", String(creatingAccount));
  authTitle.textContent = creatingAccount ? "Create your NOVA account" : "Welcome back";
  authDescription.textContent = creatingAccount
    ? "Create an account with Google or verify your email. Existing accounts will sign in."
    : "Sign in with Google or request a one-time email code.";
  showMessage(authMessage, "");
}

function errorDetail(data, status) {
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) {
    return data.detail
      .map((item) => item.msg)
      .filter(Boolean)
      .join(" ");
  }
  return `Request failed (${status}). Check the server logs for details.`;
}

async function requestJson(url, options = {}) {
  const requestOptions = {
    credentials: "same-origin",
    ...options,
  };
  let response = await fetch(url, requestOptions);
  if (response.status === 401 && !url.startsWith("/auth/")) {
    const refresh = await fetch("/auth/refresh", {
      method: "POST",
      credentials: "same-origin",
    });
    if (refresh.ok) response = await fetch(url, requestOptions);
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(errorDetail(data, response.status));
  return data;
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

function showScreen(screen) {
  authScreen.hidden = screen !== "auth";
  profileScreen.hidden = screen !== "profile";
  appShell.hidden = screen !== "app";
}

function userInitials(name) {
  return (name || "NOVA")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();
}

function openProfile(user = currentUser) {
  document.querySelector("#profile-name").value = "";
  profileBackground.value = "learner";
  professionInput.value = "";
  goalInput.value = "";
  document.querySelector("#profile-response-mode").value = "minimal";
  if (user?.profile) {
    document.querySelector("#profile-name").value = user.profile.full_name || "";
    profileBackground.value = user.profile.background_type || "learner";
    professionInput.value = user.profile.profession || "";
    goalInput.value = user.profile.goal || "";
    document.querySelector("#profile-response-mode").value =
      user.profile.preferred_response_mode || "minimal";
  }
  updateProfilePrompts();
  showMessage(profileMessage, "");
  document.querySelector("#profile-title").textContent =
    user?.profile?.is_profile_complete ? "Your profile" : "Tell NOVA about you";
  document.querySelector("#profile-save").textContent =
    user?.profile?.is_profile_complete ? "Save profile" : "Save and continue";
  showScreen("profile");
}

function enterApp(user) {
  currentUser = user;
  const name = user.profile?.full_name || user.email || "NOVA user";
  document.querySelector("#profile-open").textContent = userInitials(name);
  document.querySelector("#profile-open").title = `Edit profile for ${name}`;
  showScreen("app");
  connectionLabel.textContent = "System ready";
}

function updateProfilePrompts() {
  const prompts = {
    professional: {
      label: "Role or professional field",
      placeholder: "e.g. Product designer, healthcare, small business owner",
      goal: "e.g. Plan projects, improve workflows, or grow my business",
    },
    student: {
      label: "Course or field of study",
      placeholder: "e.g. Computer science, biology, high school",
      goal: "e.g. Understand difficult topics and prepare for exams",
    },
    learner: {
      label: "What are you learning?",
      placeholder: "e.g. Spanish, web development, personal finance",
      goal: "e.g. Build a steady learning plan and practice regularly",
    },
    skill_seeker: {
      label: "Skill you want to acquire",
      placeholder: "e.g. Public speaking, data analysis, project management",
      goal: "e.g. Develop this skill with practical projects and feedback",
    },
  };
  const selected = prompts[profileBackground.value] || prompts.learner;
  professionLabel.textContent = selected.label;
  professionInput.placeholder = selected.placeholder;
  goalInput.placeholder = selected.goal;
}

function addArtifact(message, artifact) {
  if (artifact.kind !== "website" || typeof artifact.content !== "string") return;
  const artifactPanel = document.createElement("section");
  artifactPanel.className = "build-artifact";

  const toolbar = document.createElement("div");
  toolbar.className = "artifact-toolbar";
  const label = document.createElement("strong");
  label.textContent = "Website preview";
  const download = document.createElement("button");
  download.type = "button";
  download.className = "text-button";
  download.textContent = "Download HTML";
  download.addEventListener("click", () => {
    const blob = new Blob([artifact.content], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = (artifact.filename || "nova-website.html").replace(/[^\w.-]/g, "_");
    anchor.click();
    URL.revokeObjectURL(url);
  });
  toolbar.append(label, download);

  const previewDocument = new DOMParser().parseFromString(artifact.content, "text/html");
  const policy = document.createElement("meta");
  policy.httpEquiv = "Content-Security-Policy";
  policy.content = "default-src 'none'; img-src data: blob:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; font-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'";
  previewDocument.head.prepend(policy);

  const preview = document.createElement("iframe");
  preview.className = "website-preview";
  preview.title = "Generated website preview";
  preview.setAttribute("sandbox", "allow-scripts");
  preview.referrerPolicy = "no-referrer";
  preview.srcdoc = `<!doctype html>${previewDocument.documentElement.outerHTML}`;
  artifactPanel.append(toolbar, preview);
  message.querySelector(".message-content").append(artifactPanel);
}

function addMessage(role, content, agentName, artifact = null) {
  welcome.hidden = true;
  conversation.hidden = false;
  const message = document.createElement("article");
  message.className = `message ${role}`;

  const avatar = document.createElement("div");
  avatar.className = "message-avatar";
  avatar.textContent = role === "user" ? userInitials(currentUser?.profile?.full_name) : "N";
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
  if (artifact) addArtifact(message, artifact);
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

function updateModeUi() {
  buildModeToggle.classList.toggle("active", buildMode);
  buildModeToggle.setAttribute("aria-pressed", String(buildMode));
  input.placeholder = buildMode
    ? "Describe the website you want NOVA to build..."
    : "Ask NOVA anything...";
  connectionLabel.textContent = buildMode ? "Website builder ready" : "System ready";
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
  connectionLabel.textContent = buildMode ? "Building website" : "Agents working";
  const typing = showTyping();

  try {
    const data = await requestJson("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query,
        conversation_id: conversationId,
        mode: buildMode ? "build" : "chat",
      }),
    });

    conversationId = data.conversation_id;
    localStorage.setItem(`${storageKey}-id`, conversationId);
    typing.remove();
    const agent = data.agent ? `${data.agent[0].toUpperCase()}${data.agent.slice(1)} agent` : "NOVA";
    addMessage("assistant", data.answer, agent, data.artifact);
    connectionLabel.textContent = buildMode ? "Website ready" : "System ready";
  } catch (error) {
    typing.remove();
    addMessage("assistant error", error.message || "Unable to reach NOVA. Check that the backend is running.", "Something went wrong");
    connectionLabel.textContent = "Connection issue";
  } finally {
    sendButton.disabled = false;
    input.focus();
  }
}

async function configureGoogleSignIn() {
  try {
    const config = await requestJson("/auth/config");
    if (!config.google_client_id) {
      document.querySelector("#google-config-note").hidden = false;
      showMessage(authMessage, "Google sign-in is not configured on this server.", true);
      return;
    }
    document.querySelector("#google-origin-note").hidden = false;

    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.onload = () => {
      if (!window.google?.accounts?.id) {
        showMessage(authMessage, "Google sign-in could not be loaded. Check your network connection.", true);
        return;
      }
      window.google.accounts.id.initialize({
        client_id: config.google_client_id,
        callback: handleGoogleCredential,
      });
      window.google.accounts.id.renderButton(document.querySelector("#google-signin"), {
        theme: "outline",
        size: "large",
        shape: "rectangular",
        text: "continue_with",
        width: 280,
      });
    };
    script.onerror = () => showMessage(authMessage, "Google sign-in could not be loaded.", true);
    document.head.append(script);
  } catch (error) {
    showMessage(authMessage, error.message, true);
  }
}

async function handleGoogleCredential(response) {
  showMessage(authMessage, "Signing you in...");
  try {
    const result = await requestJson("/auth/google", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ credential: response.credential }),
    });
    finishAuthentication(result);
  } catch (error) {
    showMessage(authMessage, error.message, true);
  }
}

function finishAuthentication(result) {
  currentUser = result.user;
  if (result.requires_onboarding) {
    openProfile(currentUser);
  } else {
    enterApp(currentUser);
  }
}

async function restoreSession() {
  let response = await fetch("/auth/session", { credentials: "same-origin" });
  if (response.status === 401) {
    const refresh = await fetch("/auth/refresh", {
      method: "POST",
      credentials: "same-origin",
    });
    if (!refresh.ok) return null;
    response = await fetch("/auth/session", { credentials: "same-origin" });
  }
  const data = await response.json().catch(() => ({}));
  if (response.status === 401) return null;
  if (!response.ok) throw new Error(errorDetail(data, response.status));
  return data?.user || null;
}

async function signOut() {
  try {
    await requestJson("/auth/logout", { method: "POST" });
  } catch (error) {
    showToast(error.message);
  } finally {
    currentUser = null;
    conversationId = null;
    recentPrompt = null;
    localStorage.removeItem(`${storageKey}-id`);
    localStorage.removeItem(`${storageKey}-prompt`);
    setRecentPrompt(null);
    conversation.replaceChildren();
    conversation.hidden = true;
    welcome.hidden = false;
    showScreen("auth");
    showMessage(authMessage, "You have been signed out.");
  }
}

async function start() {
  setRecentPrompt(recentPrompt);
  updateModeUi();
  await configureGoogleSignIn();
  try {
    const user = await restoreSession();
    if (!user) {
      showScreen("auth");
      return;
    }
    currentUser = user;
    if (!user.profile?.is_profile_complete) {
      openProfile(user);
      return;
    }
    enterApp(user);
  } catch (error) {
    showScreen("auth");
    showMessage(authMessage, error.message, true);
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
  updateModeUi();
  input.value = "";
  autoResize();
  input.focus();
});

buildModeToggle.addEventListener("click", () => {
  buildMode = !buildMode;
  conversationId = null;
  localStorage.removeItem(`${storageKey}-id`);
  updateModeUi();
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
  showToast("Chat and Website Builder are available. More specialized agents can be added here.");
});

document.querySelector("#profile-open").addEventListener("click", async () => {
  try {
    currentUser.profile = await requestJson("/profile");
    openProfile(currentUser);
  } catch (error) {
    showToast(error.message);
  }
});

profileBackground.addEventListener("change", updateProfilePrompts);
profileForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const saveButton = document.querySelector("#profile-save");
  saveButton.disabled = true;
  showMessage(profileMessage, "Saving your profile...");
  try {
    const profile = await requestJson("/profile", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        full_name: document.querySelector("#profile-name").value.trim(),
        background_type: profileBackground.value,
        profession: professionInput.value.trim(),
        goal: goalInput.value.trim(),
        preferred_response_mode: document.querySelector("#profile-response-mode").value,
      }),
    });
    currentUser.profile = profile;
    enterApp(currentUser);
  } catch (error) {
    showMessage(profileMessage, error.message, true);
  } finally {
    saveButton.disabled = false;
  }
});

document.querySelector("#profile-logout").addEventListener("click", signOut);
document.querySelector("#logout-button").addEventListener("click", signOut);

signInModeButton.addEventListener("click", () => setAuthMode("signin"));
signUpModeButton.addEventListener("click", () => setAuthMode("signup"));

emailCodeRequestForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const email = document.querySelector("#auth-email").value.trim();
  const button = document.querySelector("#email-code-button");
  button.disabled = true;
  showMessage(authMessage, "Requesting a verification code...");
  try {
    await requestJson("/auth/otp/email/request", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    });
    emailCodeVerifyForm.hidden = false;
    document.querySelector("#auth-otp").focus();
    showMessage(
      authMessage,
      authMode === "signup"
        ? "If this address can receive email, a code has been sent. A new account is created after verification."
        : "If this address can receive email, a code has been sent.",
    );
  } catch (error) {
    showMessage(authMessage, error.message, true);
  } finally {
    button.disabled = false;
  }
});

document.querySelector("#auth-email").addEventListener("input", () => {
  emailCodeVerifyForm.hidden = true;
  document.querySelector("#auth-otp").value = "";
});

emailCodeVerifyForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = document.querySelector("#email-verify-button");
  button.disabled = true;
  showMessage(authMessage, "Verifying your email...");
  try {
    const result = await requestJson("/auth/otp/email/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: document.querySelector("#auth-email").value.trim(),
        otp: document.querySelector("#auth-otp").value,
      }),
    });
    finishAuthentication(result);
  } catch (error) {
    showMessage(authMessage, error.message, true);
  } finally {
    button.disabled = false;
  }
});

if (localStorage.getItem("nova-mas-theme") === "dark") document.body.classList.add("dark");
setAuthMode("signin");
start();
