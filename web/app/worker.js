// SPDX-License-Identifier: GPL-3.0-or-later
// Worker di RimTag web: carica Python (Pyodide), Manifold e HarfBuzz e fa
// girare lo stesso codice dell'app per computer, senza bloccare la pagina.

// Le librerie e i font arrivano da jsDelivr (CDN gratuito), così il sito su
// Netlify consuma pochissima banda; se il CDN non risponde si usano le copie
// pubblicate insieme alla pagina (lib/ e fonts/).
const CDN = "https://cdn.jsdelivr.net/";
const PYODIDE = CDN + "pyodide/v314.0.8/full/";
const MANIFOLD = CDN + "npm/manifold-3d@3.5.5/manifold.js";
const HARFBUZZ = CDN + "npm/harfbuzzjs@1.6.4/dist/index.mjs";
// web/build.py mette qui il tag della versione (i font del repository a quel tag)
const FONTS = CDN + "gh/steve-linux/Rimtag@__RIMTAG_TAG__/rimtag/fonts/";

let py = null;
let api = null;
const ready = init();

async function importEither(cdn, local) {
  try {
    return await import(cdn);
  } catch (e) {
    console.warn("CDN non raggiungibile, uso la copia locale:", cdn, e);
    return import(local);
  }
}

async function fetchEither(cdn, local) {
  try {
    const r = await fetch(cdn);
    if (r.ok) return r;
  } catch (e) {
    console.warn("CDN non raggiungibile:", cdn, e);
  }
  return fetch(local);
}

function progress(text) {
  postMessage({ progress: text });
}

async function init() {
  progress("Carico Python…");
  const { loadPyodide } = await import(PYODIDE + "pyodide.mjs");
  const [pyodide, manifold, hb] = await Promise.all([
    loadPyodide({ indexURL: PYODIDE }),
    importEither(MANIFOLD, "./lib/manifold/manifold.js").then(async (m) => {
      const wasm = await m.default();
      wasm.setup();
      return wasm;
    }),
    importEither(HARFBUZZ, "./lib/harfbuzz/index.mjs"),
  ]);
  globalThis.RT_MANIFOLD = manifold;
  globalThis.RT_HB = hb;
  py = pyodide;

  progress("Carico le librerie di geometria…");
  await py.loadPackage(["numpy", "shapely", "fonttools"]);

  progress("Carico RimTag…");
  const zip = await (await fetch("rimtag-py.zip")).arrayBuffer();
  py.unpackArchive(zip, "zip", { extractDir: "/home/pyodide/rt" });
  py.runPython("import sys; sys.path.insert(0, '/home/pyodide/rt')");
  api = py.pyimport("webapi");
}

async function ensureFont(name) {
  const file = api.font_file(name);
  if (!file) return;
  const enc = encodeURIComponent(file);
  const r = await fetchEither(FONTS + enc, "fonts/" + enc);
  if (!r.ok) throw new Error("font non trovato: " + file);
  api.save_font(file, new Uint8Array(await r.arrayBuffer()));
}

function toPy(obj) {
  return py.toPy(obj);
}

function fromPy(value) {
  if (value && typeof value.toJs === "function") {
    const out = value.toJs({ dict_converter: Object.fromEntries, create_pyproxies: false });
    value.destroy();
    return out;
  }
  return value;
}

function cleanError(e) {
  // dall'errore Python tiene solo l'ultima riga (il messaggio vero)
  const text = String(e && e.message ? e.message : e);
  const lines = text.trim().split("\n");
  const last = lines[lines.length - 1];
  return last.replace(/^\w+(Error|Exception): /, "");
}

const commands = {
  async options() {
    return fromPy(api.options());
  },
  async build({ params, material, price }) {
    await ensureFont(params.font);
    const r = fromPy(api.build(toPy(params), material, price));
    const buf = (b) => (b instanceof Uint8Array ? b.slice().buffer : new Uint8Array(b).buffer);
    return {
      base: { v: new Float32Array(buf(r.base_v)), t: new Uint32Array(buf(r.base_t)) },
      text: { v: new Float32Array(buf(r.text_v)), t: new Uint32Array(buf(r.text_t)) },
      size: r.size, grams: r.grams, cost: r.cost, warnings: r.warnings,
    };
  },
  async export({ params, fmt, kerf, engrave }) {
    await ensureFont(params.font);
    const data = fromPy(api.export(toPy(params), fmt, kerf, engrave));
    return new Uint8Array(data).slice();
  },
  async exportPlate({ params, names, fmt, plateW, plateD, kerf, engrave }) {
    await ensureFont(params.font);
    const r = fromPy(api.export_plate(toPy(params), toPy(names), fmt, plateW, plateD, kerf, engrave));
    return { files: r.files.map((f) => new Uint8Array(f).slice()), errors: r.errors, count: r.count };
  },
  async setLogo({ key, rgba, width, height }) {
    api.set_logo(key, rgba, width, height);
    return true;
  },
};

onmessage = async (ev) => {
  const { id, cmd, args } = ev.data;
  try {
    await ready;
    const result = await commands[cmd](args || {});
    postMessage({ id, ok: true, result });
  } catch (e) {
    console.error(e);
    postMessage({ id, ok: false, error: cleanError(e) });
  }
};

ready.then(
  () => postMessage({ ready: true }),
  (e) => postMessage({ fatal: String(e && e.message ? e.message : e) }),
);
