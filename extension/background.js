// All engine calls go through the service worker: token never touches the page.
const BASE = "http://127.0.0.1:8765";
const ALLOWED = /^\/(listing\/\d{1,15}|listings\?ids=[\d,]{1,1700}|shop\/[A-Za-z0-9]{1,40})$/;

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (!sender.tab || !ALLOWED.test(msg.path || "")) { reply({ error: "bad request" }); return false; }
  chrome.storage.local.get("token").then(async ({ token }) => {
    if (!token) return reply({ error: "no-token" });
    try {
      const r = await fetch(BASE + msg.path, { headers: { "X-Intel-Token": token } });
      if (r.status === 401) return reply({ error: "bad-token" });
      reply(await r.json());
    } catch (e) {
      reply({ error: "offline" });
    }
  });
  return true; // async reply
});
