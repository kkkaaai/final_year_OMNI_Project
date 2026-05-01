/**
 * OMNI Browser Relay -- Chrome Extension Service Worker
 *
 * Maintains WebSocket connection to OMNI backend.
 * Forwards CDP commands to attached Chrome tabs via chrome.debugger API.
 */

// -- State --
let ws = null;
let attachedTabId = null;
let reconnectTimer = null;
const RELAY_URL_KEY = "omni_relay_url";
const DEFAULT_RELAY_URL = "ws://localhost:8000/ws/browser-relay";
const RECONNECT_DELAY_MS = 3000;
const FOCUS_SETTLE_DELAY_MS = 100;
const CHAR_TYPE_DELAY_MS = 30;
const PROTOCOL_VERSION = "1.1";
const MAX_SELECTOR_LENGTH = 500;

/**
 * Escape a string for safe insertion into a single-quoted JS string literal.
 * Prevents breakout via quotes, backslashes, newlines, template literals, etc.
 */
function escapeForJsString(str) {
  if (str.length > MAX_SELECTOR_LENGTH) {
    str = str.slice(0, MAX_SELECTOR_LENGTH);
  }
  return str
    .replace(/\\/g, "\\\\")
    .replace(/'/g, "\\'")
    .replace(/"/g, '\\"')
    .replace(/\n/g, "\\n")
    .replace(/\r/g, "\\r")
    .replace(/\t/g, "\\t")
    .replace(/\$/g, "\\$")
    .replace(/`/g, "\\`");
}

// ============================================================
// WebSocket Connection
// ============================================================

async function getRelayUrl() {
  const result = await chrome.storage.local.get(RELAY_URL_KEY);
  return result[RELAY_URL_KEY] || DEFAULT_RELAY_URL;
}

async function connect() {
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
    return;
  }

  const url = await getRelayUrl();
  console.log(`[OMNI] Connecting to ${url}`);

  try {
    ws = new WebSocket(url);
  } catch (e) {
    console.error("[OMNI] WebSocket creation failed:", e);
    scheduleReconnect();
    return;
  }

  ws.onopen = () => {
    console.log("[OMNI] Connected to backend");
    clearReconnectTimer();
    wsSend({ event: "connected", version: PROTOCOL_VERSION });
    if (attachedTabId !== null) {
      notifyTabAttached(attachedTabId);
    }
    updateBadge();
  };

  ws.onmessage = async (event) => {
    let msg;
    try {
      msg = JSON.parse(event.data);
    } catch (e) {
      console.error("[OMNI] Bad JSON from backend:", event.data);
      return;
    }
    await handleCommand(msg);
  };

  ws.onclose = () => {
    console.log("[OMNI] WebSocket closed");
    ws = null;
    updateBadge();
    scheduleReconnect();
  };

  ws.onerror = (error) => {
    console.error("[OMNI] WebSocket error:", error);
  };
}

function scheduleReconnect() {
  clearReconnectTimer();
  reconnectTimer = setTimeout(() => connect(), RECONNECT_DELAY_MS);
}

function clearReconnectTimer() {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
}

function wsSend(data) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(data));
  }
}

// ============================================================
// Tab Attachment (chrome.debugger)
// ============================================================

async function attachTab(tabId) {
  if (attachedTabId !== null) {
    await detachTab();
  }

  try {
    await chrome.debugger.attach({ tabId }, "1.3");
    attachedTabId = tabId;
    console.log(`[OMNI] Attached to tab ${tabId}`);
    await notifyTabAttached(tabId);
    updateBadge();
    return { success: true };
  } catch (e) {
    console.error(`[OMNI] Failed to attach to tab ${tabId}:`, e);
    return { success: false, error: e.message };
  }
}

async function detachTab() {
  if (attachedTabId === null) return;

  try {
    await chrome.debugger.detach({ tabId: attachedTabId });
  } catch (e) {
    console.warn("[OMNI] Detach warning:", e.message);
  }
  attachedTabId = null;
  wsSend({ event: "tab_detached" });
  updateBadge();
}

async function notifyTabAttached(tabId) {
  try {
    const tab = await chrome.tabs.get(tabId);
    wsSend({
      event: "tab_attached",
      tabId,
      url: tab.url || "",
      title: tab.title || "",
    });
  } catch (e) {
    wsSend({ event: "tab_attached", tabId, url: "", title: "" });
  }
}

// -- Tab lifecycle listeners --

chrome.tabs.onRemoved.addListener((tabId) => {
  if (tabId === attachedTabId) {
    attachedTabId = null;
    wsSend({ event: "tab_detached" });
    updateBadge();
  }
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (tabId === attachedTabId && changeInfo.url) {
    wsSend({
      event: "tab_updated",
      tabId,
      url: changeInfo.url,
      title: changeInfo.title || "",
    });
  }
});

chrome.debugger.onDetach.addListener((source, reason) => {
  if (source.tabId === attachedTabId) {
    console.log(`[OMNI] Debugger detached: ${reason}`);
    attachedTabId = null;
    wsSend({ event: "tab_detached" });
    updateBadge();
  }
});

// ============================================================
// Command Handling
// ============================================================

async function handleCommand(msg) {
  const { id, action, params } = msg;
  if (!id || !action) return;

  let result;
  try {
    switch (action) {
      case "navigate":
        result = await cmdNavigate(params);
        break;
      case "click":
        result = await cmdClick(params);
        break;
      case "fill":
        result = await cmdFill(params);
        break;
      case "type":
        result = await cmdType(params);
        break;
      case "snapshot":
        result = await cmdSnapshot();
        break;
      case "ping":
        result = { success: true, data: { pong: true } };
        break;
      default:
        result = { success: false, error: `Unknown action: ${action}` };
    }
  } catch (e) {
    result = { success: false, error: e.message };
  }

  wsSend({ id, ...result });
}

// -- navigate --

async function cmdNavigate(params) {
  const { url } = params;
  if (!url) return { success: false, error: "Missing url" };
  if (attachedTabId === null) return { success: false, error: "No tab attached" };

  try {
    await cdpSend("Page.navigate", { url });
    await waitForLoad();
    return { success: true, data: { url } };
  } catch (e) {
    return { success: false, error: `Navigation failed: ${e.message}` };
  }
}

// -- click --

async function cmdClick(params) {
  const { selector, strategy } = params;
  if (!selector) return { success: false, error: "Missing selector" };
  if (attachedTabId === null) return { success: false, error: "No tab attached" };

  const js = buildClickJs(selector, strategy || "css");

  try {
    const result = await cdpEval(js);
    if (result && result.result && result.result.value === true) {
      return { success: true, data: {} };
    }
    return { success: false, error: "Element not found" };
  } catch (e) {
    return { success: false, error: `Click failed: ${e.message}` };
  }
}

function buildClickJs(selector, strategy) {
  const escaped = escapeForJsString(selector);

  if (strategy === "text") {
    // Use DOM querySelectorAll + text filtering instead of XPath to avoid injection
    return `(() => {
      const target = '${escaped}'.toLowerCase();
      const candidates = document.querySelectorAll('a, button, [role="button"], [role="link"], input[type="submit"], input[type="button"]');
      for (const el of candidates) {
        if (el.textContent.trim().toLowerCase().includes(target) ||
            (el.value && el.value.toLowerCase().includes(target)) ||
            (el.getAttribute('aria-label') || '').toLowerCase().includes(target)) {
          el.scrollIntoView({ block: 'center', behavior: 'instant' });
          el.click();
          return true;
        }
      }
      return false;
    })()`;
  }

  if (strategy === "role") {
    return `(() => {
      let el = document.querySelector('[role="button"][aria-label*="${escaped}" i]');
      if (!el) el = document.querySelector('button[aria-label*="${escaped}" i]');
      if (!el) {
        const buttons = document.querySelectorAll('button, [role="button"]');
        for (const btn of buttons) {
          if (btn.textContent.trim().toLowerCase().includes('${escaped}'.toLowerCase())) {
            el = btn; break;
          }
        }
      }
      if (!el) return false;
      el.scrollIntoView({ block: 'center', behavior: 'instant' });
      el.click();
      return true;
    })()`;
  }

  // Default: CSS selector
  return `(() => {
    const el = document.querySelector('${escaped}');
    if (!el) return false;
    el.scrollIntoView({ block: 'center', behavior: 'instant' });
    el.click();
    return true;
  })()`;
}

// -- fill --

async function cmdFill(params) {
  const { selector, value, strategy, progressive } = params;
  if (!selector) return { success: false, error: "Missing selector" };
  if (value === undefined) return { success: false, error: "Missing value" };
  if (attachedTabId === null) return { success: false, error: "No tab attached" };

  if (!progressive) {
    // Original bulk fill via JS
    const js = buildFillJs(selector, value, strategy || "css");
    try {
      const result = await cdpEval(js);
      if (result && result.result && result.result.value === true) {
        return { success: true, data: {} };
      }
      return { success: false, error: "Input not found" };
    } catch (e) {
      return { success: false, error: `Fill failed: ${e.message}` };
    }
  }

  // Progressive: find + focus element, then type character by character via CDP
  const focusJs = buildFocusJs(selector, strategy || "css");
  try {
    const result = await cdpEval(focusJs);
    if (!result || !result.result || result.result.value !== true) {
      return { success: false, error: "Input not found" };
    }
  } catch (e) {
    return { success: false, error: `Focus failed: ${e.message}` };
  }

  await new Promise((r) => setTimeout(r, FOCUS_SETTLE_DELAY_MS));

  try {
    // Clear existing content
    await cdpEval(`(() => {
      const el = document.activeElement;
      if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable)) {
        if (el.isContentEditable) { el.textContent = ''; }
        else { el.value = ''; el.dispatchEvent(new Event('input', { bubbles: true })); }
      }
    })()`);

    // Type character by character
    const charDelay = Math.min(Math.max(0, params.charDelay ?? CHAR_TYPE_DELAY_MS), 200);
    for (const char of value) {
      if (char === "\n") {
        await cdpSend("Input.dispatchKeyEvent", { type: "keyDown", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
        await cdpSend("Input.dispatchKeyEvent", { type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
      } else {
        await cdpSend("Input.insertText", { text: char });
      }
      await new Promise((r) => setTimeout(r, charDelay));
    }
    return { success: true, data: {} };
  } catch (e) {
    return { success: false, error: `Progressive type failed: ${e.message}` };
  }
}

function buildFocusJs(selector, strategy) {
  const escapedSel = escapeForJsString(selector);

  const focusLogic = `
    el.scrollIntoView({ block: 'center', behavior: 'instant' });
    el.focus();
    return true;`;

  if (strategy === "placeholder") {
    return `(() => {
      let el = document.querySelector('input[placeholder*="${escapedSel}" i], textarea[placeholder*="${escapedSel}" i]');
      if (!el) el = document.querySelector('input[aria-label*="${escapedSel}" i], textarea[aria-label*="${escapedSel}" i]');
      if (!el) el = document.querySelector('[contenteditable][aria-label*="${escapedSel}" i]');
      if (!el) return false;
      ${focusLogic}
    })()`;
  }

  if (strategy === "label") {
    return `(() => {
      const target = '${escapedSel}'.toLowerCase();
      const labels = document.querySelectorAll('label');
      for (const label of labels) {
        if (label.textContent.toLowerCase().includes(target)) {
          const el = label.htmlFor ? document.getElementById(label.htmlFor) : label.querySelector('input, textarea, [contenteditable]');
          if (el) { ${focusLogic} }
        }
      }
      let el = document.querySelector('[aria-label*="' + target + '" i]');
      if (!el) return false;
      ${focusLogic}
    })()`;
  }

  // Default: CSS selector with broad fallback cascade
  return `(() => {
    let el = document.querySelector('${escapedSel}');
    if (!el) el = document.querySelector('textarea${escapedSel}');
    if (!el) el = document.querySelector('input${escapedSel}');
    if (!el) el = document.querySelector('[aria-label*="${escapedSel}" i]');
    if (!el) el = document.querySelector('[contenteditable][aria-label*="${escapedSel}" i]');
    if (!el) {
      const active = document.activeElement;
      if (active && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA' || active.isContentEditable)) el = active;
    }
    if (!el) {
      const visible = document.querySelectorAll('textarea, input[type="text"], input[type="search"], input:not([type]), [contenteditable]');
      for (const candidate of visible) {
        if (candidate.offsetParent !== null || candidate.offsetHeight > 0) { el = candidate; break; }
      }
    }
    if (!el) return false;
    ${focusLogic}
  })()`;
}

function buildFillJs(selector, value, strategy) {
  const escapedSel = escapeForJsString(selector);
  const escapedVal = escapeForJsString(value);

  const fillLogic = `
    el.scrollIntoView({ block: 'center', behavior: 'instant' });
    el.focus();
    el.value = '';
    el.value = '${escapedVal}';
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    return true;`;

  if (strategy === "placeholder") {
    return `(() => {
      let el = document.querySelector('input[placeholder*="${escapedSel}" i], textarea[placeholder*="${escapedSel}" i]');
      if (!el) el = document.querySelector('input[aria-label*="${escapedSel}" i], textarea[aria-label*="${escapedSel}" i]');
      if (!el) return false;
      ${fillLogic}
    })()`;
  }

  if (strategy === "label") {
    return `(() => {
      const target = '${escapedSel}'.toLowerCase();
      const labels = document.querySelectorAll('label');
      for (const label of labels) {
        if (label.textContent.toLowerCase().includes(target)) {
          const el = label.htmlFor ? document.getElementById(label.htmlFor) : label.querySelector('input, textarea, select');
          if (el) {
            ${fillLogic}
          }
        }
      }
      const el = document.querySelector('input[aria-label*="' + target + '" i], textarea[aria-label*="' + target + '" i]');
      if (!el) return false;
      ${fillLogic}
    })()`;
  }

  // Default: CSS selector with broad fallback cascade
  return `(() => {
    // Tier 1: Exact CSS selector
    let el = document.querySelector('${escapedSel}');
    // Tier 2: Selector as suffix on textarea/input tags
    if (!el) el = document.querySelector('textarea${escapedSel}');
    if (!el) el = document.querySelector('input${escapedSel}');
    // Tier 3: aria-label partial match
    if (!el) el = document.querySelector('[aria-label*="${escapedSel}" i]');
    // Tier 4: Currently focused editable element
    if (!el) {
      const active = document.activeElement;
      if (active && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA' || active.isContentEditable)) el = active;
    }
    // Tier 5: First visible text-like input on the page
    if (!el) {
      const visible = document.querySelectorAll('textarea, input[type="text"], input[type="search"], input:not([type])');
      for (const candidate of visible) {
        if (candidate.offsetParent !== null || candidate.offsetHeight > 0) { el = candidate; break; }
      }
    }
    if (!el) return false;
    ${fillLogic}
  })()`;
}

// -- type (CDP-level keyboard input) --

async function cmdType(params) {
  const { text, selector, strategy } = params;
  if (text === undefined) return { success: false, error: "Missing text" };
  if (attachedTabId === null) return { success: false, error: "No tab attached" };

  // If a selector is provided, click it first to focus
  if (selector) {
    const clickResult = await cmdClick({ selector, strategy: strategy || "css" });
    if (!clickResult.success) {
      const textClick = await cmdClick({ selector, strategy: "text" });
      if (!textClick.success) {
        const roleClick = await cmdClick({ selector, strategy: "role" });
        if (!roleClick.success) {
          console.warn(`[OMNI] cmdType: could not focus '${selector.slice(0, 80)}' via any click strategy, typing into active element`);
        }
      }
    }
    await new Promise((r) => setTimeout(r, FOCUS_SETTLE_DELAY_MS));
  }

  try {
    // Clear existing content in focused element
    await cdpEval(`(() => {
      const el = document.activeElement;
      if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable)) {
        if (el.isContentEditable) { el.textContent = ''; }
        else { el.value = ''; el.dispatchEvent(new Event('input', { bubbles: true })); }
      }
    })()`);

    // Progressive typing: character by character for a natural feel
    const charDelay = Math.min(Math.max(0, params.charDelay ?? CHAR_TYPE_DELAY_MS), 200);
    for (const char of text) {
      if (char === "\n") {
        await cdpSend("Input.dispatchKeyEvent", { type: "keyDown", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
        await cdpSend("Input.dispatchKeyEvent", { type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
      } else {
        await cdpSend("Input.insertText", { text: char });
      }
      await new Promise((r) => setTimeout(r, charDelay));
    }
    return { success: true, data: {} };
  } catch (e) {
    return { success: false, error: `Type failed: ${e.message}` };
  }
}

// -- snapshot --

async function cmdSnapshot() {
  if (attachedTabId === null) return { success: false, error: "No tab attached" };

  try {
    try { await cdpSend("Accessibility.enable", {}); } catch (e) { /* already enabled */ }

    const axResult = await cdpSend("Accessibility.getFullAXTree", {});
    const urlResult = await cdpEval("window.location.href");
    const titleResult = await cdpEval("document.title");

    const url = urlResult?.result?.value || "";
    const title = titleResult?.result?.value || "";
    const nodes = axResult?.nodes || [];
    const snapshot = simplifyAxTree(nodes);

    return { success: true, data: { snapshot, url, title } };
  } catch (e) {
    return { success: false, error: `Snapshot failed: ${e.message}` };
  }
}

function simplifyAxTree(nodes) {
  const simplified = [];
  for (const node of nodes) {
    if (node.ignored) continue;
    const role = node.role?.value || "";
    const name = node.name?.value || "";
    const value = node.value?.value || "";
    if (!name && !value && ["generic", "none", "InlineTextBox"].includes(role)) continue;

    const entry = { role };
    if (name) entry.name = name;
    if (value) entry.value = value;
    if (node.description?.value) entry.description = node.description.value;
    simplified.push(entry);
  }
  return simplified;
}

// ============================================================
// CDP Helpers
// ============================================================

function cdpSend(method, params = {}) {
  return new Promise((resolve, reject) => {
    if (attachedTabId === null) {
      reject(new Error("No tab attached"));
      return;
    }
    chrome.debugger.sendCommand(
      { tabId: attachedTabId },
      method,
      params,
      (result) => {
        if (chrome.runtime.lastError) {
          reject(new Error(chrome.runtime.lastError.message));
        } else {
          resolve(result);
        }
      }
    );
  });
}

function cdpEval(expression) {
  return cdpSend("Runtime.evaluate", {
    expression,
    returnByValue: true,
    awaitPromise: false,
  });
}

async function waitForLoad(timeoutMs = 10000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const result = await cdpEval("document.readyState");
      const state = result?.result?.value;
      if (state === "complete" || state === "interactive") return;
    } catch (e) {
      // Page may be navigating; retry
    }
    await new Promise((r) => setTimeout(r, 200));
  }
}

// ============================================================
// Badge
// ============================================================

function updateBadge() {
  const connected = ws !== null && ws.readyState === WebSocket.OPEN;
  const text = connected && attachedTabId ? "ON" : "";
  const color = connected
    ? (attachedTabId ? "#4CAF50" : "#2196F3")
    : "#F44336";
  chrome.action.setBadgeText({ text });
  chrome.action.setBadgeBackgroundColor({ color });
}

// ============================================================
// Message API (popup -> background)
// ============================================================

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  (async () => {
    switch (message.type) {
      case "get_status":
        sendResponse({
          connected: ws !== null && ws.readyState === WebSocket.OPEN,
          attachedTabId,
          relayUrl: await getRelayUrl(),
        });
        break;
      case "attach_tab":
        sendResponse(await attachTab(message.tabId));
        break;
      case "detach_tab":
        await detachTab();
        sendResponse({ success: true });
        break;
      case "set_relay_url":
        await chrome.storage.local.set({ [RELAY_URL_KEY]: message.url });
        if (ws) ws.close();
        await connect();
        sendResponse({ success: true });
        break;
      case "reconnect":
        if (ws) ws.close();
        await connect();
        sendResponse({ success: true });
        break;
      default:
        sendResponse({ error: "Unknown message type" });
    }
  })();
  return true; // Keep channel open for async response
});

// ============================================================
// Startup
// ============================================================

connect();
