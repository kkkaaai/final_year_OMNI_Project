/**
 * OMNI-FT Browser Relay -- Popup UI
 * Shows connection status and allows attaching/detaching tabs.
 */

const statusBox = document.getElementById("statusBox");
const tabInfo = document.getElementById("tabInfo");
const attachBtn = document.getElementById("attachBtn");
const detachBtn = document.getElementById("detachBtn");
const reconnectBtn = document.getElementById("reconnectBtn");
const relayUrlInput = document.getElementById("relayUrl");

async function refreshStatus() {
  const response = await chrome.runtime.sendMessage({ type: "get_status" });

  if (response.connected) {
    if (response.attachedTabId) {
      statusBox.className = "status connected";
      statusBox.textContent = "Connected & Tab Attached";
      attachBtn.style.display = "none";
      detachBtn.style.display = "block";
      try {
        const tab = await chrome.tabs.get(response.attachedTabId);
        tabInfo.style.display = "block";
        tabInfo.textContent = `${tab.title || "Untitled"}\n${tab.url || ""}`;
      } catch (e) {
        tabInfo.style.display = "none";
      }
    } else {
      statusBox.className = "status partial";
      statusBox.textContent = "Connected (no tab attached)";
      attachBtn.style.display = "block";
      detachBtn.style.display = "none";
      tabInfo.style.display = "none";
    }
  } else {
    statusBox.className = "status disconnected";
    statusBox.textContent = "Disconnected from backend";
    attachBtn.style.display = "none";
    detachBtn.style.display = "none";
    tabInfo.style.display = "none";
  }

  relayUrlInput.value = response.relayUrl || "";
}

attachBtn.addEventListener("click", async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab) return;

  const result = await chrome.runtime.sendMessage({
    type: "attach_tab",
    tabId: tab.id,
  });

  if (!result.success) {
    statusBox.className = "status disconnected";
    statusBox.textContent = `Failed: ${result.error}`;
  }

  await refreshStatus();
});

detachBtn.addEventListener("click", async () => {
  await chrome.runtime.sendMessage({ type: "detach_tab" });
  await refreshStatus();
});

reconnectBtn.addEventListener("click", async () => {
  const newUrl = relayUrlInput.value.trim();
  if (newUrl) {
    await chrome.runtime.sendMessage({ type: "set_relay_url", url: newUrl });
  } else {
    await chrome.runtime.sendMessage({ type: "reconnect" });
  }
  setTimeout(refreshStatus, 1000);
});

relayUrlInput.addEventListener("change", async () => {
  const newUrl = relayUrlInput.value.trim();
  if (newUrl) {
    await chrome.runtime.sendMessage({ type: "set_relay_url", url: newUrl });
  }
});

refreshStatus();
setInterval(refreshStatus, 2000);
