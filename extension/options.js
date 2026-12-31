document.getElementById("s").onclick = async () => {
  const token = document.getElementById("t").value.trim();
  await chrome.storage.local.set({ token });
  document.getElementById("m").textContent = token ? "Saved." : "Cleared.";
};
