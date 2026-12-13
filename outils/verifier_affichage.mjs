// Vérifie qu'aucun écran ne dépasse à droite sur téléphone et tablette.
//
// Usage (l'application doit tourner, par exemple avec `python -m app`) :
//   node outils/verifier_affichage.mjs http://127.0.0.1:8770 [dossier_captures]
//
// Pilote Microsoft Edge sans fenêtre (protocole DevTools, Node 22 ou plus) : pour chaque
// écran et chaque largeur (320, 375, 768 px), mesure la largeur réelle de la page, liste les
// textes qui sortent de leur boîte et enregistre une capture pleine page.
// Edge sans fenêtre ne descend pas sous ~500 px avec --window-size : c'est pourquoi la
// largeur est émulée ici (comme le mode téléphone de F12), sinon la capture paraît coupée.
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const base = (process.argv[2] || "http://127.0.0.1:8770").replace(/\/$/, "");
const dossier = process.argv[3] || join(tmpdir(), "prospecteur-captures");
const LARGEURS = [320, 375, 768];
const EDGE = ["C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Microsoft/Edge/Application/msedge.exe"].find(existsSync);
const PORT = 9334;
const attendre = (ms) => new Promise((r) => setTimeout(r, ms));

// Écrans : 1, 2 (s'il y a une recherche, sinon il renvoie vers 1), 3, 4 (premier cabinet), 5.
const chemins = ["/", "/recherche-en-cours", "/prospects", "/reglages"];

mkdirSync(dossier, { recursive: true });
const edge = spawn(EDGE, ["--headless=new", "--disable-gpu", "--hide-scrollbars", `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${join(tmpdir(), "prospecteur-edge-verif")}`, "about:blank"], { stdio: "ignore" });
let cibles;
for (let i = 0; i < 50 && !cibles; i++) {
  try { cibles = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json(); } catch { await attendre(200); }
}
const ws = new WebSocket(cibles.find((c) => c.type === "page").webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r));
let n = 0; const attente = new Map();
ws.addEventListener("message", (e) => { const m = JSON.parse(e.data); if (attente.has(m.id)) { attente.get(m.id)(m.result); attente.delete(m.id); } });
const cmd = (method, params = {}) => new Promise((r) => { const id = ++n; attente.set(id, r); ws.send(JSON.stringify({ id, method, params })); });

const MESURE = `(() => {
  const W = document.documentElement.clientWidth, sw = document.documentElement.scrollWidth, defauts = [];
  for (const el of document.querySelectorAll('body *')) {
    if (getComputedStyle(el).overflowX === 'visible' && el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1
        && ![...el.children].some((c) => c.scrollWidth > c.clientWidth + 1))
      defauts.push(el.tagName.toLowerCase() + ' « ' + (el.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 60) + ' »');
  }
  return { W, sw, defauts };
})()`;

await cmd("Network.enable");
await cmd("Network.setCacheDisabled", { cacheDisabled: true });
await cmd("Page.navigate", { url: base + "/prospects" });
await attendre(4000);
const cabinet = (await cmd("Runtime.evaluate", { expression: `(document.querySelector('a[href^="/cabinet/"]') || {}).pathname || ""`, returnByValue: true })).result.value;
if (cabinet) chemins.splice(3, 0, cabinet); else console.log("Aucun cabinet dans « Mes prospects » : écran 4 non vérifié.");
let problemes = 0;
for (const largeur of LARGEURS) {
  await cmd("Emulation.setDeviceMetricsOverride", { width: largeur, height: 900, deviceScaleFactor: 1, mobile: true });
  for (const chemin of chemins) {
    await cmd("Page.navigate", { url: base + chemin });
    await attendre(4000);
    // Ouvre les formulaires « Ajouter… » de l'écran 1 pour les vérifier aussi.
    await cmd("Runtime.evaluate", { expression: `[...document.querySelectorAll("button")].filter(b => /^\\+ Ajouter un/.test(b.textContent.trim())).forEach(b => b.click())` });
    await attendre(800);
    const { W, sw, defauts } = (await cmd("Runtime.evaluate", { expression: MESURE, returnByValue: true })).result.value;
    const ok = sw <= W && defauts.length === 0;
    if (!ok) problemes++;
    console.log(`${ok ? "OK      " : "DÉBORDE "} ${String(largeur).padStart(3)} px  ${chemin}${sw > W ? `  (page de ${sw} px)` : ""}`);
    for (const d of defauts) console.log("           " + d);
    const taille = (await cmd("Page.getLayoutMetrics")).cssContentSize;
    const capture = await cmd("Page.captureScreenshot", { format: "png", captureBeyondViewport: true,
      clip: { x: 0, y: 0, width: largeur, height: Math.min(taille.height, 8000), scale: 1 } });
    writeFileSync(join(dossier, `${(chemin.replace(/[^a-z0-9]+/gi, "_") || "_")}-${largeur}.png`), Buffer.from(capture.data, "base64"));
  }
}
ws.close(); edge.kill();
console.log(`\nCaptures : ${dossier}\n${problemes ? problemes + " écran(s) à corriger." : "Aucun écran ne dépasse."}`);
process.exit(problemes ? 1 : 0);
