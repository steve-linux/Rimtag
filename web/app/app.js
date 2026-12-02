// SPDX-License-Identifier: GPL-3.0-or-later
// Pagina di RimTag web: comandi, anteprima 3D (three.js) e download.
// Il calcolo vero lo fa worker.js con lo stesso codice Python dell'app.

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const SHAPE_LABELS = {
  nome: "Contorno del nome", logo: "Logo da immagine", targhetta: "Targhetta rettangolare",
  tondo: "Medaglietta tonda", ovale: "Medaglietta ovale", cuore: "Cuore", osso: "Osso",
  gatto: "Gatto", orsetto: "Orsetto", albero: "Albero di Natale", bastoncino: "Bastoncino di zucchero",
};
const NAME_SHAPES = ["nome", "logo", "targhetta", "tondo", "ovale", "cuore", "osso", "gatto", "orsetto"];
const MEDALS = ["tondo", "ovale", "cuore", "osso", "gatto", "orsetto"];
const NUM = ["cap_height", "shape_height", "bold", "text_thickness", "base_thickness", "border", "pattern_size",
  "glass_thickness", "slot_depth", "hook_length", "stem_diameter", "key_hole", "key_pos", "logo_size",
  "logo_threshold", "nfc_diameter", "nfc_thickness"];
const SEL = ["shape", "font", "text_style", "pattern", "mount", "descender", "key_side"];
const BOOL = ["flat", "uppercase", "nfc", "logo_invert", "logo_with_name"];
const COLORS = ["base_color", "text_color"];
const STORE = "rimtag-web-v1";

const $ = (id) => document.getElementById(id);
let ready = false;
let running = false;
let again = false;
let timer = 0;

// ---------- worker ----------
const worker = new Worker("worker.js", { type: "module" });
let nextId = 1;
const pending = new Map();
worker.onmessage = (ev) => {
  const m = ev.data;
  if (m.progress) { $("loading").textContent = m.progress; return; }
  if (m.fatal) {
    $("loading").innerHTML = "Non riesco a caricare RimTag in questo browser.<br><small>" + escapeHtml(m.fatal) + "</small>";
    document.querySelector("#overlay .spinner").style.display = "none";
    return;
  }
  if (m.ready) { onReady(); return; }
  const p = pending.get(m.id);
  if (!p) return;
  pending.delete(m.id);
  m.ok ? p.resolve(m.result) : p.reject(new Error(m.error));
};
function call(cmd, args, transfer) {
  return new Promise((resolve, reject) => {
    const id = nextId++;
    pending.set(id, { resolve, reject });
    worker.postMessage({ id, cmd, args }, transfer || []);
  });
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

// ---------- anteprima 3D ----------
const canvas = $("view");
let renderer = null;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
} catch (e) {
  // niente WebGL (browser vecchio o accelerazione spenta): disegno dall'alto in 2D
  console.warn("WebGL non disponibile, anteprima 2D", e);
  canvas.style.display = "none";
  $("hint").textContent = "Anteprima vista dall'alto (questo browser non ha il 3D)";
}
const flatView = $("flat-view");
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(35, 1, 0.5, 5000);
camera.up.set(0, 0, 1);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.dampingFactor = 0.12;
scene.add(new THREE.HemisphereLight(0xffffff, 0x8890a0, 1.6));
const sun = new THREE.DirectionalLight(0xffffff, 1.8);
sun.position.set(-60, -90, 160);
scene.add(sun);
const fill = new THREE.DirectionalLight(0xffffff, 0.5);
fill.position.set(80, 60, 40);
scene.add(fill);

const group = new THREE.Group();
scene.add(group);
let grid = null;
// la vista si riadatta col primo risultato chiesto dopo un cambio di forma
// (non con un calcolo vecchio ancora in corso)
let buildSeq = 0;
let frameFrom = 1;

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

function applyTheme() {
  if (!renderer) return;
  scene.background = new THREE.Color(css("--view-bg"));
  if (lastSize) rebuildGrid(lastSize);
  requestRender();
}
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", applyTheme);

function resize() {
  if (!renderer) return;
  const r = canvas.parentElement.getBoundingClientRect();
  renderer.setSize(r.width, r.height, false);
  camera.aspect = r.width / Math.max(r.height, 1);
  camera.updateProjectionMatrix();
  requestRender();
}
new ResizeObserver(resize).observe(canvas.parentElement);

let renderQueued = false;
function requestRender() {
  if (!renderer || renderQueued) return;
  renderQueued = true;
  requestAnimationFrame(() => {
    renderQueued = false;
    const moving = controls.update();
    renderer.render(scene, camera);
    if (moving) requestRender();
  });
}
controls.addEventListener("change", requestRender);

function makeMesh(data, color) {
  if (!data.t.length) return null;
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(data.v, 3));
  g.setIndex(new THREE.BufferAttribute(data.t, 1));
  const flat = g.toNonIndexed(); // spigoli vivi: una normale per faccia
  g.dispose();
  flat.computeVertexNormals();
  const mat = new THREE.MeshStandardMaterial({ color, roughness: 0.55, metalness: 0.02 });
  return new THREE.Mesh(flat, mat);
}

let lastSize = null;
function rebuildGrid(size) {
  if (grid) { group.parent.remove(grid); grid.geometry.dispose(); grid.material.dispose(); grid = null; }
  if (!$("grid").checked) return;
  const step = 10;
  const half = Math.max(size[0], size[1]) * 1.1 + 6 * step;
  const n = Math.ceil(half / step);
  const cx = Math.round(size[0] / 2 / step) * step, cy = Math.round(size[1] / 2 / step) * step;
  const pos = [], col = [];
  const minor = new THREE.Color(css("--grid-minor")), major = new THREE.Color(css("--grid-major"));
  for (let i = -n; i <= n; i++) {
    const c = i % 5 === 0 ? major : minor;
    pos.push(cx + i * step, cy - n * step, -0.02, cx + i * step, cy + n * step, -0.02);
    pos.push(cx - n * step, cy + i * step, -0.02, cx + n * step, cy + i * step, -0.02);
    for (let k = 0; k < 4; k++) col.push(c.r, c.g, c.b);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
  grid = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ vertexColors: true }));
  scene.add(grid);
}

function showModel(r, params, seq) {
  if (!renderer) { drawFlat(r, params); return; }
  for (const m of [...group.children]) { group.remove(m); m.geometry.dispose(); m.material.dispose(); }
  const base = makeMesh(r.base, params.base_color);
  const text = makeMesh(r.text, params.text_color);
  if (base) group.add(base);
  if (text) group.add(text);
  lastSize = r.size;
  rebuildGrid(r.size);
  if (seq >= frameFrom) { frame(r.size); frameFrom = Infinity; }
  requestRender();
}

// vista dall'alto in SVG: i triangoli rivolti in su della base e della scritta
function topFaces(data, minZ) {
  const v = data.v, t = data.t, out = [];
  for (let i = 0; i < t.length; i += 3) {
    const a = t[i] * 3, b = t[i + 1] * 3, c = t[i + 2] * 3;
    const nz = (v[b] - v[a]) * (v[c + 1] - v[a + 1]) - (v[b + 1] - v[a + 1]) * (v[c] - v[a]);
    if (nz > 1e-9 && v[a + 2] >= minZ) out.push(`M${v[a]} ${-v[a + 1]}L${v[b]} ${-v[b + 1]}L${v[c]} ${-v[c + 1]}Z`);
  }
  return out.join("");
}
function drawFlat(r, params) {
  const [w, h] = r.size, m = 4;
  const stroke = (col) => `fill="${col}" stroke="${col}" stroke-width="0.15" stroke-linejoin="round"`;
  flatView.innerHTML = `<svg viewBox="${-m} ${-h - m} ${w + 2 * m} ${h + 2 * m}" width="100%" height="100%">
    <path d="${topFaces(r.base, 0.01)}" ${stroke(params.base_color)}/>
    <path d="${topFaces(r.text, 0.01)}" ${stroke(params.text_color)}/></svg>`;
  flatView.hidden = false;
  lastSize = r.size;
}

function frame(size) {
  const [w, h, z] = size;
  const c = new THREE.Vector3(w / 2, h / 2, z / 2);
  const radius = Math.hypot(w, h, z) / 2;
  const dist = radius / Math.sin(THREE.MathUtils.degToRad(camera.fov / 2)) * (camera.aspect < 1 ? 1.25 / camera.aspect : 1.1);
  const dir = new THREE.Vector3(0, -0.75, 1).normalize();
  camera.position.copy(c).addScaledVector(dir, dist);
  controls.target.copy(c);
  controls.update();
}
if (renderer) canvas.addEventListener("dblclick", () => { if (lastSize) { frame(lastSize); requestRender(); } });

// ---------- comandi ----------
function names() {
  return $("names").value.split("\n").map((s) => s.trim()).filter(Boolean);
}
let selected = 0;

function renderPick() {
  const list = names();
  if (selected >= list.length) selected = Math.max(list.length - 1, 0);
  const box = $("pick");
  box.innerHTML = "";
  list.forEach((n, i) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = n;
    if (i === selected) b.className = "on";
    b.onclick = () => { selected = i; renderPick(); schedule(); };
    box.appendChild(b);
  });
}

function currentName() {
  const shape = $("shape").value;
  if (shape === "logo" && !$("logo_with_name").checked) return "logo";
  return names()[selected] || null;
}

function params(name) {
  const p = { name };
  for (const k of NUM) p[k] = parseFloat($(k).value) || 0;
  for (const k of SEL) p[k] = $(k).value;
  for (const k of BOOL) p[k] = $(k).checked;
  for (const k of COLORS) p[k] = $(k).value;
  if (logoKey) p.logo_path = logoKey;
  return p;
}

function updateVisibility() {
  const shape = $("shape").value;
  const free = NAME_SHAPES.includes(shape);
  const m = free ? $("mount").value : "fessura";
  const flat = (shape === "nome" || shape === "logo") && $("flat").checked;
  const faced = shape === "targhetta" || MEDALS.includes(shape);
  const rules = {
    tall: !free, free, flatable: shape === "nome" || shape === "logo", notflat: !flat,
    border: free && !flat, faced, patterned: faced && $("pattern").value !== "nessuno",
    glass: m === "fessura" || m === "gancio", slot: m === "fessura", hook: m === "gancio",
    ring: m === "anello", key: m === "portachiavi", nfc: $("nfc").checked,
    textcolor: !flat && $("text_style").value !== "incisa",
  };
  for (const el of document.querySelectorAll("[data-when]")) el.hidden = !rules[el.dataset.when];
  $("logo-box").hidden = shape !== "logo";
  $("cap_height").closest(".row").classList.toggle("off", shape === "logo" && !$("logo_with_name").checked);
}

// ---------- calcolo ----------

function schedule(delay = 250) {
  saveState();
  clearTimeout(timer);
  timer = setTimeout(update, delay);
}

async function update() {
  if (!ready) return;
  if (running) { again = true; return; }
  const name = currentName();
  if (!name) {
    showMessages(["Scrivi almeno un nome."], true);
    return;
  }
  running = true;
  $("busy").classList.add("on");
  const p = params(name);
  const seq = ++buildSeq;
  try {
    const r = await call("build", { params: p, material: $("material").value, price: parseFloat($("price").value) || 0 });
    showModel(r, p, seq);
    const [w, h, z] = r.size;
    $("size").textContent = [w, h, z].map((x) => x.toFixed(1).replace(".", ",")).join(" × ") + " mm";
    $("stats").textContent = `Filamento: ${r.grams.toFixed(1).replace(".", ",")} g · circa ${r.cost.toFixed(2).replace(".", ",")} €`;
    showMessages(r.warnings, false);
  } catch (e) {
    showMessages([e.message], true);
  } finally {
    running = false;
    $("busy").classList.remove("on");
    if (again) { again = false; update(); }
  }
}

function showMessages(list, error) {
  $("messages").innerHTML = list.map((t) => `<div class="${error ? "err" : "warn"}">${escapeHtml(t)}</div>`).join("");
}

// ---------- logo ----------
let logoKey = "";
let logoCount = 0;

async function loadLogo(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    let w = img.naturalWidth || 600, h = img.naturalHeight || 600;
    const isSvg = file.type === "image/svg+xml" || file.name.toLowerCase().endsWith(".svg");
    const k = isSvg ? 600 / Math.max(w, h) : Math.min(1, 600 / Math.max(w, h));
    w = Math.max(1, Math.round(w * k)); h = Math.max(1, Math.round(h * k));
    const c = document.createElement("canvas");
    c.width = w; c.height = h;
    const ctx = c.getContext("2d");
    ctx.drawImage(img, 0, 0, w, h);
    const data = ctx.getImageData(0, 0, w, h).data;
    logoKey = `/tmp/logo-${++logoCount}.img`;
    const rgba = new Uint8Array(data.buffer.slice(0));
    await call("setLogo", { key: logoKey, rgba, width: w, height: h }, [rgba.buffer]);
    schedule(0);
  } catch (e) {
    showMessages(["Immagine non leggibile: " + e.message], true);
  } finally {
    URL.revokeObjectURL(url);
  }
}

// ---------- download ----------
function safeName(s) {
  return (s.normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/[^\w-]+/g, "_").replace(/^_+|_+$/g, "") || "targhetta");
}
const MIME = { stl: "model/stl", "3mf": "model/3mf", svg: "image/svg+xml", dxf: "application/dxf" };

function download(bytes, filename, fmt) {
  const blob = new Blob([bytes], { type: MIME[fmt] || "application/octet-stream" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

async function withButtons(fn) {
  const btns = document.querySelectorAll("[data-fmt],[data-plate]");
  btns.forEach((b) => (b.disabled = true));
  $("dl-msg").textContent = "Preparo il file…";
  try {
    await fn();
  } catch (e) {
    $("dl-msg").textContent = "";
    showMessages([e.message], true);
  } finally {
    btns.forEach((b) => (b.disabled = !ready));
  }
}

document.querySelectorAll("[data-fmt]").forEach((b) => b.addEventListener("click", () => withButtons(async () => {
  const name = currentName();
  if (!name) throw new Error("Scrivi almeno un nome.");
  const fmt = b.dataset.fmt;
  const data = await call("export", { params: params(name), fmt, kerf: parseFloat($("kerf").value) || 0, engrave: $("engrave").checked });
  download(data, `${safeName(name)}.${fmt}`, fmt);
  $("dl-msg").textContent = `Scaricato ${safeName(name)}.${fmt}`;
})));

document.querySelectorAll("[data-plate]").forEach((b) => b.addEventListener("click", () => withButtons(async () => {
  const list = $("shape").value === "logo" && !$("logo_with_name").checked ? ["logo"] : names();
  if (!list.length) throw new Error("Scrivi almeno un nome.");
  const fmt = b.dataset.plate;
  const r = await call("exportPlate", {
    params: params(list[0]), names: list, fmt,
    plateW: parseFloat($("plate_w").value) || 256, plateD: parseFloat($("plate_d").value) || 256,
    kerf: parseFloat($("kerf").value) || 0, engrave: $("engrave").checked,
  });
  r.files.forEach((data, i) => {
    const file = r.files.length === 1 ? `piatto.${fmt}` : `piatto_${i + 1}.${fmt}`;
    setTimeout(() => download(data, file, fmt), i * 400);
  });
  const what = r.files.length === 1 ? "1 piatto" : `${r.files.length} piatti`;
  $("dl-msg").textContent = `${r.count} nomi su ${what}.`;
  if (r.errors.length) showMessages(r.errors, true);
})));

// ---------- stato salvato nel browser ----------
function saveState() {
  try {
    const s = { names: $("names").value, selected };
    for (const k of [...NUM, ...SEL, ...COLORS, "material", "price", "kerf", "plate_w", "plate_d"]) s[k] = $(k).value;
    for (const k of [...BOOL, "engrave", "grid"]) s[k] = $(k).checked;
    localStorage.setItem(STORE, JSON.stringify(s));
  } catch { /* niente memoria: pazienza */ }
}

function loadState() {
  let s = null;
  try { s = JSON.parse(localStorage.getItem(STORE) || "null"); } catch { s = null; }
  if (!s) return;
  if (typeof s.names === "string") $("names").value = s.names;
  selected = s.selected | 0;
  for (const [k, v] of Object.entries(s)) {
    const el = $(k);
    if (!el || k === "names") continue;
    if (el.type === "checkbox") el.checked = !!v;
    else if (el.tagName === "SELECT") { if ([...el.options].some((o) => o.value === v)) el.value = v; }
    else el.value = v;
  }
  if ($("shape").value === "logo") $("shape").value = "nome"; // l'immagine non resta salvata
}

// ---------- avvio ----------
async function onReady() {
  const opts = await call("options");
  $("font").innerHTML = opts.fonts.map((f) => `<option>${escapeHtml(f)}</option>`).join("");
  $("shape").innerHTML = opts.shapes.map((s) => `<option value="${s}">${SHAPE_LABELS[s] || s}</option>`).join("");
  $("version").textContent = "Versione " + opts.version + " · ";
  $("material").innerHTML = opts.materials.map((m) => `<option>${escapeHtml(m)}</option>`).join("");
  loadState();
  ready = true;
  document.querySelectorAll("[data-fmt],[data-plate]").forEach((b) => (b.disabled = false));
  $("overlay").classList.add("hidden");
  renderPick();
  updateVisibility();
  update();
}

document.querySelectorAll("[data-fmt],[data-plate]").forEach((b) => (b.disabled = true));
$("panel").addEventListener("input", (ev) => {
  const id = ev.target.id;
  if (id === "logo_file") return;
  if (id === "names") renderPick();
  updateVisibility();
  if (["kerf", "engrave", "plate_w", "plate_d"].includes(id)) { saveState(); return; }
  if (id === "grid") { saveState(); if (lastSize) rebuildGrid(lastSize); requestRender(); return; }
  if (id === "base_color" || id === "text_color") {
    // i colori non cambiano la forma: basta ridipingere
    if (!renderer) { schedule(0); return; }
    const [b, t] = group.children;
    if (b) b.material.color.set($("base_color").value);
    if (t) t.material.color.set($("text_color").value);
    requestRender();
    saveState();
    return;
  }
  if (id === "shape") frameFrom = buildSeq + 1;
  schedule(id === "names" ? 400 : 250);
});
$("panel").addEventListener("change", (ev) => {
  if (ev.target.id === "logo_file" && ev.target.files[0]) loadLogo(ev.target.files[0]);
});
applyTheme();
resize();
