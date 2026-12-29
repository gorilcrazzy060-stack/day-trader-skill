/* 3D Çalışma Masası sahnesi (three.js, yerel dosya). Yalnız görüntü: veri ve kararlar masa3d.js'ten gelir.
   Ölçüler metredir. Masa yerel ekseni: ajan +z tarafında oturur, -z'ye (ekranlarına) bakar. */
import * as T from "./vendor/three.min.js";

const V3 = (x, y, z) => new T.Vector3(x, y, z);
const M4 = (x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, sx = 1, sy = sx, sz = sx) => new T.Matrix4().compose(V3(x, y, z), new T.Quaternion().setFromEuler(new T.Euler(rx, ry, rz)), V3(sx, sy, sz));
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const DESK_W = 1.72, DESK_D = 0.86;
export const STATUS = { ok: "#22c55e", warn: "#f59e0b", block: "#ef4444", wait: "#60a5fa", off: "#807c6f", idle: "#555444", work: "#eceae6" };

/* ---------- yordamsal dokular ---------- */
function canvas(w, h, draw) { const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d"), w, h); return c; }
function tex(c, rx = 1, ry = 1, srgb = true) { const t = new T.CanvasTexture(c); t.wrapS = t.wrapT = T.RepeatWrapping; t.repeat.set(rx, ry); if (srgb) t.colorSpace = T.SRGBColorSpace; t.anisotropy = 8; return t; }
let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
function woodPlank(x, X, Y, W, H, base) {
  const l = base[2] + (rnd() - 0.5) * 7; x.save(); x.beginPath(); x.rect(X, Y, W, H); x.clip();
  x.fillStyle = `hsl(${base[0] + rnd() * 5},${base[1]}%,${l}%)`; x.fillRect(X, Y, W, H);
  for (let i = 0; i < H / 1.6; i++) { const y = Y + rnd() * H, a = rnd() * 5, f = 0.004 + rnd() * 0.01, ph = rnd() * 6; x.strokeStyle = `hsla(${base[0] - 4},${base[1] + 8}%,${l * (rnd() > 0.5 ? 0.55 : 1.35)}%,${0.05 + rnd() * 0.16})`; x.lineWidth = 0.5 + rnd() * 1.4; x.beginPath(); for (let k = 0; k <= W; k += 16) x.lineTo(X + k, y + Math.sin(k * f + ph) * a); x.stroke(); }
  x.restore();
}
const woodTop = () => canvas(1024, 512, (x, w, h) => woodPlank(x, 0, 0, w, h, [24, 42, 27]));
const woodFloor = () => canvas(1024, 1024, (x, w, h) => { const n = 8, ph = h / n; for (let r = 0; r < n; r++) { let X = -rnd() * 400; while (X < w) { const L = 380 + rnd() * 260; woodPlank(x, X, r * ph, L, ph, [28, 24, 24]); x.fillStyle = "rgba(0,0,0,.55)"; x.fillRect(X, r * ph, 2, ph); X += L; } x.fillStyle = "rgba(0,0,0,.55)"; x.fillRect(0, r * ph, w, 2); } });
const fabric = () => canvas(256, 256, (x, w, h) => { x.fillStyle = "#808080"; x.fillRect(0, 0, w, h); for (let i = 0; i < 9000; i++) { const v = 90 + rnd() * 90; x.fillStyle = `rgb(${v},${v},${v})`; x.fillRect(rnd() * w, rnd() * h, 2, 1); } });
const fur = () => canvas(256, 256, (x, w, h) => { x.fillStyle = "#777"; x.fillRect(0, 0, w, h); for (let i = 0; i < 5200; i++) { const v = 40 + rnd() * 190, X = rnd() * w, Y = rnd() * h; x.strokeStyle = `rgba(${v},${v},${v},.6)`; x.lineWidth = 0.6 + rnd(); x.beginPath(); x.moveTo(X, Y); x.lineTo(X + (rnd() - 0.5) * 5, Y + 7 + rnd() * 9); x.stroke(); } });
const wrinkle = () => canvas(256, 256, (x, w, h) => { x.fillStyle = "#999"; x.fillRect(0, 0, w, h); for (let i = 0; i < 260; i++) { const X = rnd() * w, Y = rnd() * h, v = 60 + rnd() * 60; x.strokeStyle = `rgba(${v},${v},${v},.5)`; x.lineWidth = 0.8 + rnd() * 1.2; x.beginPath(); x.moveTo(X, Y); x.quadraticCurveTo(X + 12, Y + (rnd() - 0.5) * 12, X + 20 + rnd() * 22, Y + (rnd() - 0.5) * 8); x.stroke(); } });
function skyline(hour) {
  const night = hour < 6 || hour >= 19, dusk = !night && (hour < 8 || hour >= 17);
  return canvas(2048, 768, (x, w, h) => {
    const g = x.createLinearGradient(0, 0, 0, h), st = night ? ["#050914", "#0d1a33", "#2a3350"] : dusk ? ["#1d2b53", "#7a4a6d", "#f0a06a"] : ["#5c94c9", "#9cc4e4", "#dfeaf2"];
    st.forEach((c, i) => g.addColorStop(i / 2, c)); x.fillStyle = g; x.fillRect(0, 0, w, h);
    if (night) for (let i = 0; i < 160; i++) { x.fillStyle = `rgba(255,255,255,${rnd() * 0.6})`; x.fillRect(rnd() * w, rnd() * h * 0.5, 1.5, 1.5); }
    for (let layer = 0; layer < 3; layer++) {
      let X = -20; const f = layer / 2;
      while (X < w) {
        const bw = 46 + rnd() * 90, bh = h * (0.24 + rnd() * (0.5 - f * 0.18)), y = h - bh, sh = night ? 7 + (1 - f) * 9 : dusk ? 16 + (1 - f) * 14 : 38 + (1 - f) * 26;
        x.fillStyle = `hsl(218,${night ? 34 : 20}%,${sh}%)`; x.fillRect(X, y, bw, bh); if (rnd() > 0.7) x.fillRect(X + bw / 2 - 1.5, y - 34, 3, 34);
        for (let wy = y + 9; wy < h; wy += 13) for (let wx = X + 6; wx < X + bw - 8; wx += 11) { const lit = rnd() < (night ? 0.42 : dusk ? 0.25 : 0.05); x.fillStyle = lit ? `hsla(${34 + rnd() * 18},${70}%,${62 + rnd() * 20}%,${0.35 + f * 0.5})` : `rgba(${night ? "20,30,52" : "150,180,205"},.35)`; x.fillRect(wx, wy, 6, 7); }
        X += bw + rnd() * 12;
      }
    }
  });
}

/* ---------- parça birleştirici: aynı malzemedeki parçalar tek çizim çağrısına iner ---------- */
class Kit {
  constructor() { this.by = new Map(); }
  add(mat, geo, m) { let g = geo.index ? geo.toNonIndexed() : geo.clone(); if (m) g.applyMatrix4(m); for (const k of Object.keys(g.attributes)) if (!["position", "normal", "uv"].includes(k)) g.deleteAttribute(k); if (!this.by.has(mat)) this.by.set(mat, []); this.by.get(mat).push(g); return this; }
  geos() { return [...this.by].map(([mat, list]) => [mat, T.mergeGeometries(list)]); }
}
const inst = (geos, o = new T.Group(), swap = {}) => { geos.forEach(([mat, g]) => { const m = new T.Mesh(g, swap[mat.name] || mat); m.castShadow = !mat.transparent; m.receiveShadow = true; o.add(m); }); return o; };
const box = (w, h, d, r = 0.012) => new T.RoundedBoxGeometry(w, h, d, 3, Math.min(r, w / 2.01, h / 2.01, d / 2.01));
const cyl = (a, b, h, s = 24) => new T.CylinderGeometry(a, b, h, s);
const cap = (r, l) => new T.CapsuleGeometry(r, l, 8, 18);
const sph = (r, s = 24) => new T.SphereGeometry(r, s, Math.round(s * 0.7));

export class Sahne {
  constructor(agents, teams, hooks, back = []) {
    this.hooks = hooks; this.teams = Object.fromEntries(teams.map((t) => [t.id, t])); this.clock = 0; this.last = 0; this.units = []; this.sel = null; this.active = null; this.cam = null; this.follow = true;
    const R = (this.r = new T.WebGLRenderer({ antialias: true, powerPreference: "high-performance" }));
    R.toneMapping = T.ACESFilmicToneMapping; R.toneMappingExposure = 1.0; R.shadowMap.enabled = true; R.shadowMap.type = T.PCFShadowMap; R.shadowMap.autoUpdate = false;
    this.el = R.domElement; this.el.className = "m3-gl"; this.el.setAttribute("aria-hidden", "true");
    this.scene = new T.Scene(); this.scene.background = new T.Color("#12120d"); this.scene.fog = new T.Fog("#12120d", 28, 60);
    this.camera = new T.PerspectiveCamera(42, 16 / 9, 0.05, 80);
    const pm = new T.PMREMGenerator(R); this.scene.environment = pm.fromScene(new T.RoomEnvironment(), 0.04).texture; this.scene.environmentIntensity = 0.42; pm.dispose();
    this.ctl = new T.OrbitControls(this.camera, this.el); Object.assign(this.ctl, { enableDamping: true, dampingFactor: 0.08, minDistance: 0.7, maxDistance: 27, maxPolarAngle: 1.5, minPolarAngle: 0.2, enablePan: true, zoomSpeed: 0.8 });
    this.ctl.addEventListener("start", () => { this.cam = null; hooks.onManual?.(); });
    this.mats(); this.room(); this.lights(); this.templates();
    agents.forEach((a, i) => this.units.push(this.unit(a, i))); if (back.length) this.buildBack(back);
    this.coffeeBar(); this.safe(); this.home(true); this.pointer();
    this.comp = new T.EffectComposer(R, new T.WebGLRenderTarget(4, 4, { type: T.HalfFloatType, samples: 4 }));
    this.comp.addPass(new T.RenderPass(this.scene, this.camera)); this.bloom = new T.UnrealBloomPass(new T.Vector2(4, 4), 0.3, 0.45, 1.3);
    this.comp.addPass(this.bloom); this.comp.addPass(new T.OutputPass());
    this.q = 2; this.ft = []; this.reduced = matchMedia("(prefers-reduced-motion:reduce)").matches;
  }
  mats() {
    const S = (name, o) => Object.assign(new T.MeshStandardMaterial(o), { name }), P = (name, o) => Object.assign(new T.MeshPhysicalMaterial(o), { name });
    const fb = tex(fabric(), 3, 3, false);
    this.m = {
      wood: P("wood", { map: tex(woodTop()), roughness: 0.42, clearcoat: 0.35, clearcoatRoughness: 0.35 }),
      metal: S("metal", { color: "#32322d", metalness: 0.9, roughness: 0.34 }), chrome: S("chrome", { color: "#d7d4ce", metalness: 1, roughness: 0.2 }),
      plastic: S("plastic", { color: "#181814", roughness: 0.5 }), key: S("key", { color: "#31302a", roughness: 0.65 }), fabric: S("fabric", { color: "#3b3a31", roughness: 0.95, bumpMap: fb, bumpScale: 0.6 }),
      mug: P("mug", { color: "#e9e4da", roughness: 0.3, clearcoat: 0.6 }), coffee: S("coffee", { color: "#2a1509", roughness: 0.15 }), paper: S("paper", { color: "#a9a69d", roughness: 0.9 }),
      shell: P("shell", { color: "#26262a", roughness: 0.94, sheen: 0.22, sheenRoughness: 0.6, sheenColor: new T.Color("#8d8a80"), bumpMap: fb, bumpScale: 0.8, side: T.DoubleSide }), accent: S("accent", { color: "#ffffff", roughness: 0.6 }),
      visor: P("visor", { color: "#050302", roughness: 0.08, clearcoat: 1 }), fur: S("fur", { color: "#241c17", roughness: 0.92, bumpMap: tex(fur(), 3, 2, false), bumpScale: 1.4 }), skin: S("skin", { color: "#9a6148", roughness: 0.62, bumpMap: tex(wrinkle(), 2, 2, false), bumpScale: 0.9 }), brow: S("brow", { color: "#5a3528", roughness: 0.66 }), hand: S("hand", { color: "#4a3127", roughness: 0.7 }), dark: S("dark", { color: "#1c0f0b", roughness: 0.55 }), sole: S("sole", { color: "#ddd8c8", roughness: 0.7 }),
      leaf: S("leaf", { color: "#2f6b3c", roughness: 0.6, side: T.DoubleSide }), pot: S("pot", { color: "#d8d4cb", roughness: 0.7 }), soil: S("soil", { color: "#24180f", roughness: 1 }),
    };
  }
  room() {
    const s = this.scene, m = this.m, add = (g, mat, x, y, z, rx = 0, ry = 0) => { const k = new T.Mesh(g, mat); k.position.set(x, y, z); k.rotation.set(rx, ry, 0); k.receiveShadow = true; s.add(k); return k; };
    const W = 21, D = 16, H = 4.3;
    add(new T.PlaneGeometry(W, D), new T.MeshPhysicalMaterial({ map: tex(woodFloor(), 5, 3.8), roughness: 0.55, clearcoat: 0.18, clearcoatRoughness: 0.4, envMapIntensity: 0.4 }), 0, 0, 0, -Math.PI / 2);
    const wall = new T.MeshStandardMaterial({ color: "#272620", roughness: 0.92 });
    add(new T.PlaneGeometry(8.6, H), wall, 0, H / 2, -D / 2); for (const sd of [-1, 1]) add(new T.PlaneGeometry(6.2, 1.02), wall, sd * 7.4, H - 0.51, -D / 2);      // ekran duvarı; iki yanı cam, arkası arka ofis
    add(new T.PlaneGeometry(W, D), new T.MeshStandardMaterial({ color: "#1a1915", roughness: 1 }), 0, H, 0, Math.PI / 2);
    // ön duvar: yalnız içeriden görünür; ahşap çıtalar ve ışık şeridi
    add(new T.PlaneGeometry(W, H), wall, 0, H / 2, D / 2, 0, Math.PI); { const sl = new T.PlaneGeometry(0.09, 2.9), sm = new T.MeshStandardMaterial({ color: "#5b4028", roughness: 0.7 }), im = new T.InstancedMesh(sl, sm, 92), q = new T.Matrix4(); for (let i = 0; i < 92; i++) { q.makeRotationY(Math.PI); q.setPosition(-6.8 + i * 0.15, 1.95, D / 2 - 0.03); im.setMatrixAt(i, q); } im.frustumCulled = false; s.add(im); }
    add(new T.PlaneGeometry(W, 0.03), new T.MeshStandardMaterial({ color: "#000", emissive: "#e8953a", emissiveIntensity: 1.5 }), 0, 3.6, D / 2 - 0.04, 0, Math.PI);
    // duvar ekranı
    this.wallCv = document.createElement("canvas"); this.wallCv.width = 1792; this.wallCv.height = 704; this.wallTx = tex(this.wallCv);
    add(box(7.86, 3.14, 0.1, 0.03), m.plastic, 0, 2.18, -D / 2 + 0.08); this.wallMesh = add(new T.PlaneGeometry(7.66, 3.01), new T.MeshBasicMaterial({ map: this.wallTx, toneMapped: false }), 0, 2.18, -D / 2 + 0.135);
    // LED şerit + saatler
    const led = new T.MeshStandardMaterial({ color: "#000", emissive: "#e8953a", emissiveIntensity: 1.5 }); add(new T.BoxGeometry(W, 0.02, 0.02), led, 0, 3.92, -D / 2 + 0.06); add(new T.BoxGeometry(W, 0.015, 0.02), led, 0, 0.06, -D / 2 + 0.03);
    this.clkCv = document.createElement("canvas"); this.clkCv.width = 1024; this.clkCv.height = 200; this.clkTx = tex(this.clkCv);
    for (const sd of [-1, 1]) { const t = this.clkTx.clone(); t.repeat.set(0.5, 1); t.offset.x = sd < 0 ? 0 : 0.5; (this.clks = this.clks || []).push(t); add(box(2.02, 0.8, 0.06, 0.03), m.plastic, sd * 7.4, 3.78, -D / 2 + 0.12); add(new T.PlaneGeometry(1.94, 0.74), new T.MeshBasicMaterial({ map: t, toneMapped: false }), sd * 7.4, 3.78, -D / 2 + 0.156); }
    // pencereler ve şehir
    const city = tex(skyline(new Date().getHours())), cm = new T.MeshBasicMaterial({ map: city, fog: false }), frame = m.metal;
    const glass = new T.MeshPhysicalMaterial({ color: "#9fc3e6", transparent: true, opacity: 0.08, roughness: 0.25, metalness: 0 });
    for (const sd of [-1, 1]) {
      add(new T.PlaneGeometry(26, 9.7), cm, sd * (W / 2 + 3.5), 2.9, 0, 0, -sd * Math.PI / 2); add(new T.PlaneGeometry(D, 3.6), glass, sd * W / 2, 2.2, 0, 0, -sd * Math.PI / 2);
      add(new T.BoxGeometry(0.24, 0.42, D), wall, sd * W / 2, 0.21, 0); add(new T.BoxGeometry(0.24, 0.34, D), wall, sd * W / 2, H - 0.17, 0);
      for (let z = -D / 2; z <= D / 2; z += 2) add(new T.BoxGeometry(0.1, 3.6, 0.07), frame, sd * W / 2, 2.2, z);
      add(new T.BoxGeometry(0.09, 0.05, D), frame, sd * W / 2, 1.5, 0);
    }
    // asma lineer aydınlatma
    const lum = new T.MeshStandardMaterial({ color: "#fff", emissive: "#fff1dc", emissiveIntensity: 1.5 });
    const n0 = s.children.length;
    for (const z of [-3.6, 0, 3.6]) for (const x of [-4.6, 4.6]) { add(box(6.2, 0.09, 0.14, 0.02), frame, x, 3.42, z); add(new T.BoxGeometry(6.1, 0.012, 0.1), lum, x, 3.37, z); for (const k of [-2.8, 2.8]) add(cyl(0.006, 0.006, 0.86, 6), frame, x + k, 3.88, z); }
    this.lamps = s.children.slice(n0);
    // bitkiler
    const pk = new Kit(); pk.add(m.pot, new T.LatheGeometry([[0, 0], [0.17, 0], [0.23, 0.42], [0.2, 0.42], [0.19, 0.36], [0, 0.36]].map((p) => new T.Vector2(...p)), 32)).add(m.soil, new T.CircleGeometry(0.19, 24), M4(0, 0.37, 0, -Math.PI / 2));
    for (let k = 0; k < 26; k++) { const a = k * 2.4, up = 0.55 + rnd() * 0.75, out = 0.22 + rnd() * 0.36, g = new T.PlaneGeometry(0.15, 0.46, 2, 6), p = g.attributes.position; for (let q = 0; q < p.count; q++) { const v = p.getY(q) / 0.46 + 0.5; p.setX(q, p.getX(q) * Math.sin(Math.PI * Math.min(0.97, v + 0.06))); p.setZ(q, -v * v * 0.16 + Math.abs(p.getX(q)) * 0.4); } g.computeVertexNormals(); pk.add(m.leaf, g, M4(Math.sin(a) * out, 0.35 + up * 0.8, Math.cos(a) * out, 0.75, a, 0)); pk.add(m.leaf, cyl(0.006, 0.009, up, 5), M4(Math.sin(a) * out * 0.45, 0.35 + up * 0.36, Math.cos(a) * out * 0.45, 0.5 * Math.cos(a), 0, -0.5 * Math.sin(a))); }
    const pg = pk.geos(); for (const [x, z, sc] of [[-9.7, 6.4, 1], [9.7, 6.4, 1], [-4.25, -7.35, 0.85], [4.25, -7.35, 0.85], [-9.9, -12.6, 1], [9.9, -12.6, 1]]) { const g = inst(pg); g.position.set(x, 0, z); g.scale.setScalar(sc); g.rotation.y = x; s.add(g); }
    // sunucu dolabı
    this.rackLeds = []; const rk = new Kit().add(m.plastic, box(0.8, 2, 0.8, 0.02), M4(0, 1, 0)); for (let k = 0; k < 14; k++) rk.add(m.metal, box(0.7, 0.1, 0.02, 0.006), M4(0, 0.2 + k * 0.128, 0.405)); const rg = rk.geos();
    for (const x of [-0.45, 0.45]) { const g = inst(rg); g.position.set(x, 0, -12.6); s.add(g); for (let k = 0; k < 14; k++) { const l = new T.Mesh(new T.BoxGeometry(0.05, 0.012, 0.004), new T.MeshBasicMaterial({ color: k % 5 ? "#22c55e" : "#38bdf8" })); l.position.set(x + 0.24, 0.2 + k * 0.128, -12.18); s.add(l); this.rackLeds.push(l); } }
  }
  lights() {
    const s = this.scene; s.add(new T.HemisphereLight("#eeeae0", "#2a2018", 0.35));
    const d = (this.sun = new T.DirectionalLight("#ffeed8", 1.5)); d.position.set(4.5, 11, 6.5); d.target.position.set(0, 0, -0.5); d.castShadow = true; d.shadow.mapSize.set(2048, 2048); Object.assign(d.shadow.camera, { left: -11, right: 11, top: 9.5, bottom: -9.5, near: 1, far: 26 }); d.shadow.bias = -0.0004; d.shadow.normalBias = 0.025; d.shadow.radius = 5; s.add(d, d.target);
    this.spot = new T.SpotLight("#fff4e2", 0, 9, 0.42, 0.7, 1.4); this.spot.position.set(0, 4.1, 0); s.add(this.spot, this.spot.target);
  }
  templates() {
    const m = this.m, dk = new Kit();
    dk.add(m.wood, box(DESK_W, 0.036, DESK_D, 0.012), M4(0, 0.732, 0));
    for (const x of [-0.76, 0.76]) { dk.add(m.metal, box(0.05, 0.7, 0.05), M4(x, 0.36, -0.02)).add(m.metal, box(0.06, 0.03, 0.72), M4(x, 0.016, 0)); }
    dk.add(m.metal, box(1.5, 0.05, 0.05), M4(0, 0.69, -0.1)).add(m.metal, box(1.5, 0.3, 0.014), M4(0, 0.54, -0.36));
    // ana ekran + dikey ekran (ayak, kol, kasa)
    dk.add(m.metal, cyl(0.1, 0.11, 0.014), M4(-0.17, 0.757, -0.22)).add(m.metal, cyl(0.017, 0.017, 0.26), M4(-0.17, 0.88, -0.24)).add(m.plastic, box(0.79, 0.47, 0.022, 0.01), M4(-0.17, 1.07, -0.2));
    dk.add(m.metal, cyl(0.08, 0.09, 0.014), M4(0.53, 0.757, -0.17)).add(m.metal, cyl(0.015, 0.015, 0.26), M4(0.53, 0.88, -0.19)).add(m.plastic, box(0.33, 0.53, 0.02, 0.01), M4(0.53, 1.06, -0.15, 0, -0.38));
    // klavye, fare, altlık
    dk.add(m.fabric, box(0.76, 0.004, 0.27, 0.002), M4(0.02, 0.752, 0.2)).add(m.plastic, box(0.43, 0.016, 0.14, 0.006), M4(-0.06, 0.762, 0.2, 0.04));
    for (let r = 0; r < 4; r++) for (let c = 0; c < 13; c++) dk.add(m.key, new T.BoxGeometry(0.026, 0.008, 0.025), M4(-0.06 + (c - 6) * 0.0315, 0.773 + (1.5 - r) * -0.0012, 0.152 + r * 0.031, 0.04));
    dk.add(m.plastic, sph(0.034, 18), M4(0.29, 0.766, 0.21, 0, 0, 0, 0.85, 0.5, 1.35));
    // kupa, defter, kâğıt, kalem
    dk.add(m.mug, new T.LatheGeometry([[0, 0], [0.036, 0], [0.04, 0.095], [0.036, 0.095], [0.033, 0.01], [0, 0.01]].map((p) => new T.Vector2(...p)), 28), M4(-0.7, 0.75, 0.12)).add(m.mug, new T.TorusGeometry(0.026, 0.006, 10, 20), M4(-0.742, 0.8, 0.12)).add(m.coffee, new T.CircleGeometry(0.035, 24), M4(-0.7, 0.832, 0.12, -Math.PI / 2));
    dk.add(m.paper, box(0.21, 0.012, 0.297, 0.002), M4(0.62, 0.757, 0.17, 0, 0.16)).add(m.paper, new T.BoxGeometry(0.21, 0.001, 0.297), M4(0.6, 0.765, 0.16, 0, 0.3)).add(m.chrome, cyl(0.004, 0.004, 0.14, 10), M4(0.61, 0.771, 0.17, Math.PI / 2, 0, 0.7));
    dk.add(m.chrome, cyl(0.013, 0.013, 0.15, 14), M4(0.79, 0.82, -0.32));      // durum kulesi ayağı
    this.gDesk = dk.geos();
    const ck = new Kit(); ck.add(m.fabric, box(0.5, 0.075, 0.48, 0.035), M4(0, 0.455, 0)).add(m.fabric, box(0.45, 0.58, 0.05, 0.024), M4(0, 0.86, 0.265, 0.12)).add(m.plastic, box(0.06, 0.42, 0.03), M4(0, 0.6, 0.292, 0.06)).add(m.metal, cyl(0.026, 0.026, 0.3), M4(0, 0.27, 0));
    for (let k = 0; k < 5; k++) { const a = (k * Math.PI * 2) / 5; ck.add(m.metal, box(0.045, 0.028, 0.3), M4(Math.sin(a) * 0.15, 0.1, Math.cos(a) * 0.15, 0, a)).add(m.plastic, sph(0.032, 12), M4(Math.sin(a) * 0.29, 0.033, Math.cos(a) * 0.29)); }
    for (const x of [-0.285, 0.285]) ck.add(m.plastic, box(0.055, 0.025, 0.27), M4(x, 0.665, 0.02)).add(m.metal, box(0.022, 0.2, 0.05), M4(x, 0.56, 0.06)); this.gChair = ck.geos();
    /* goril: kapüşonlu oturan gövde (kalça merkezi 0,0,0), yüzü -z'ye bakar */
    const b = new Kit(), prof = [[0, -0.05], [0.13, -0.05], [0.158, 0], [0.15, 0.05], [0.166, 0.12], [0.17, 0.24], [0.186, 0.36], [0.186, 0.44], [0.15, 0.515], [0.085, 0.56], [0, 0.57]].map((p) => new T.Vector2(...p));
    b.add(m.shell, new T.LatheGeometry(prof, 44), M4(0, 0, 0, 0, 0, 0, 1.14, 1, 0.82)).add(m.shell, new T.TorusGeometry(0.143, 0.02, 12, 44), M4(0, -0.03, 0, Math.PI / 2, 0, 0, 1.16, 0.84, 1));
    b.add(m.shell, new T.TorusGeometry(0.098, 0.036, 14, 40), M4(0, 0.558, 0.012, Math.PI / 2 + 0.34, 0, 0, 1.06, 1.05, 1)).add(m.shell, sph(0.1, 28), M4(0, 0.53, 0.105, 0.35, 0, 0, 1.1, 1.05, 0.62)).add(m.fur, cyl(0.07, 0.08, 0.12), M4(0, 0.575, 0));
    b.add(m.shell, box(0.21, 0.13, 0.04, 0.018), M4(0, 0.11, -0.125, 0.05)); for (const x of [-1, 1]) b.add(m.accent, cap(0.0036, 0.13), M4(x * 0.036, 0.425, -0.152, 0.1, 0, x * 0.05)).add(m.metal, cap(0.0046, 0.014), M4(x * 0.04, 0.352, -0.16, 0.1));
    b.add(m.accent, box(0.2, 0.024, 0.006, 0.003), M4(0, 0.33, 0.151, 0.02));
    for (const x of [-1, 1]) {
      b.add(m.shell, sph(0.084), M4(x * 0.2, 0.452, 0, 0, 0, 0, 1, 0.98, 1.02));
    }
    this.gBodyUp = b.geos();
    for (const x of [-1, 1]) {
      b.add(m.shell, cap(0.08, 0.27), M4(x * 0.112, 0, -0.2, Math.PI / 2 - 0.03)).add(m.shell, sph(0.078), M4(x * 0.12, 0, -0.42)).add(m.shell, cap(0.063, 0.25), M4(x * 0.122, -0.2, -0.43, 0.02)).add(m.shell, new T.TorusGeometry(0.052, 0.014, 10, 26), M4(x * 0.122, -0.37, -0.43, Math.PI / 2));
      b.add(m.dark, box(0.094, 0.066, 0.2, 0.03), M4(x * 0.124, -0.432, -0.475)).add(m.sole, box(0.102, 0.028, 0.232, 0.013), M4(x * 0.124, -0.474, -0.482)).add(m.accent, box(0.097, 0.011, 0.07, 0.004), M4(x * 0.124, -0.416, -0.487));
    }
    this.gBody = b.geos();
    // yürüyen bacak: uyluk, baldır, ayakkabı (eklem noktası 0,0,0; uzunluk +z)
    this.TH = 0.43; this.SH = 0.41;
    this.gThigh = new Kit().add(m.shell, cap(0.083, this.TH - 0.1), M4(0, 0, this.TH / 2, Math.PI / 2)).add(m.shell, sph(0.076), M4(0, 0, this.TH)).geos();
    this.gShin = new Kit().add(m.shell, new T.CylinderGeometry(0.07, 0.054, this.SH - 0.03, 24), M4(0, 0, this.SH / 2 - 0.02, -Math.PI / 2)).add(m.shell, new T.TorusGeometry(0.05, 0.014, 10, 26), M4(0, 0, this.SH - 0.05)).geos();
    this.gShoe = new Kit().add(m.dark, box(0.094, 0.066, 0.2, 0.03), M4(0, -0.03, -0.045)).add(m.sole, box(0.102, 0.028, 0.232, 0.013), M4(0, -0.068, -0.052)).add(m.accent, box(0.097, 0.011, 0.07, 0.004), M4(0, -0.012, -0.057)).geos();
    // baş: kafatası + tepe, kabarık tüy, yüz plakası, kaş kemeri, ağız-burun, kulaklar
    const h = new Kit(); h.add(m.fur, sph(0.114, 36), M4(0, 0.132, 0.014, 0, 0, 0, 0.94, 1.02, 1.04)).add(m.fur, sph(0.074, 24), M4(0, 0.212, 0.03, 0.2, 0, 0, 0.86, 0.62, 1.15)).add(m.fur, sph(0.082, 24), M4(0, 0.045, 0, 0, 0, 0, 1.12, 0.8, 0.95));
    const tuft = new T.ConeGeometry(0.0095, 0.03, 4, 1, true), up = V3(0, 1, 0), q = new T.Quaternion(), one = V3(1, 1, 1);
    for (let k = 0; k < 900; k++) { const y = 1 - (k / 899) * 1.62, r = Math.sqrt(Math.max(0, 1 - y * y)), a = k * 2.39996, n = V3(Math.cos(a) * r, y, Math.sin(a) * r); if (n.z < -0.42 && n.y < 0.62) continue; const p = V3(n.x * 0.106, 0.134 + n.y * (n.y > 0 ? 0.118 : 0.11), 0.016 + n.z * 0.114), d = n.clone(); d.y -= 0.85; d.z += 0.75; d.x += (rnd() - 0.5) * 0.5; q.setFromUnitVectors(up, d.normalize()); h.add(m.fur, tuft.clone(), new T.Matrix4().compose(p, q, one.clone().multiplyScalar(0.7 + rnd() * 0.6))); }
    h.add(m.skin, sph(0.092, 36), M4(0, 0.118, -0.036, 0, 0, 0, 0.9, 0.82, 0.9)).add(m.skin, sph(0.064, 36), M4(0, 0.063, -0.098, 0.12, 0, 0, 1.1, 0.8, 0.94)).add(m.skin, sph(0.045, 24), M4(0, 0.03, -0.088, 0, 0, 0, 1.12, 0.62, 0.95)).add(m.brow, sph(0.025, 24), M4(0, 0.1, -0.142, 0.3, 0, 0, 1.15, 0.72, 0.62)).add(m.brow, cap(0.013, 0.04, 8), M4(0, 0.125, -0.12, 0.35));
    const my = (x) => 0.043 + Math.pow(x / 0.05, 2) * 0.011 + x * 0.07, mz = (x) => -0.098 - 0.0605 * Math.sqrt(Math.max(0.02, 1 - Math.pow(x / 0.0705, 2) - Math.pow((my(x) - 0.063) / 0.0515, 2))) - 0.0012;
    h.add(m.dark, new T.TubeGeometry(new T.CatmullRomCurve3([-0.05, -0.036, -0.018, 0, 0.018, 0.036, 0.05].map((x) => V3(x, my(x), mz(x)))), 28, 0.0026, 8));
    for (const x of [-1, 1]) h.add(m.brow, cap(0.0175, 0.042), M4(x * 0.034, 0.156, -0.103, 0, x * -0.3, Math.PI / 2 + x * 0.17)).add(m.dark, sph(0.0195, 20), M4(x * 0.036, 0.128, -0.1025, 0, 0, 0, 1.15, 0.72, 0.6)).add(m.dark, sph(0.0068, 12), M4(x * 0.0125, 0.097, -0.1555, 0, 0, 0, 1.15, 0.8, 0.6)).add(m.fur, sph(0.036, 18), M4(x * 0.082, 0.07, -0.03, 0, 0, 0, 0.75, 1.25, 1));
    this.gHead = h.geos();
    const ek = new Kit(); for (const x of [-1, 1]) ek.add(m.skin, sph(0.036, 24), M4(x * 0.122, 0.142, 0.012, 0, x * -0.35, x * -0.12, 0.34, 1.12, 0.85)).add(m.brow, sph(0.022, 18), M4(x * 0.13, 0.142, 0.004, 0, x * -0.35, x * -0.12, 0.34, 1.12, 0.85)); this.gEars = ek.geos();
    this.gHood = new Kit().add(m.shell, new T.SphereGeometry(0.165, 36, 22, 0, Math.PI * 2, 0.98, Math.PI - 0.98), M4(0, 0.118, 0.012, -Math.PI / 2, 0, 0, 0.94, 1, 1.08)).add(m.shell, new T.TorusGeometry(0.137, 0.013, 10, 44), M4(0, 0.118, -0.08, 0, 0, 0, 0.94, 1.08, 1)).geos();
    this.gHeadset = new Kit().add(m.plastic, new T.TorusGeometry(0.136, 0.01, 10, 36, Math.PI), M4(0, 0.13, 0.014, 0, 0, 0, 1, 1.02, 1)).add(m.plastic, cyl(0.043, 0.043, 0.034, 24), M4(-0.136, 0.125, 0.012, 0, 0, Math.PI / 2)).add(m.plastic, cyl(0.043, 0.043, 0.034, 24), M4(0.136, 0.125, 0.012, 0, 0, Math.PI / 2)).add(m.accent, new T.TorusGeometry(0.03, 0.005, 8, 28), M4(-0.154, 0.125, 0.012, 0, Math.PI / 2)).add(m.accent, new T.TorusGeometry(0.03, 0.005, 8, 28), M4(0.154, 0.125, 0.012, 0, Math.PI / 2)).geos();
    this.LU = 0.255; this.LF = 0.245;      // üst kol, ön kol
    this.gUp = new Kit().add(m.shell, cap(0.057, this.LU - 0.05), M4(0, 0, this.LU / 2, Math.PI / 2)).add(m.shell, sph(0.056), M4(0, 0, this.LU)).geos();
    const fa = new Kit().add(m.shell, new T.CylinderGeometry(0.054, 0.042, this.LF - 0.03, 24), M4(0, 0, this.LF / 2 - 0.015, -Math.PI / 2)).add(m.shell, new T.TorusGeometry(0.036, 0.011, 10, 26), M4(0, 0, this.LF - 0.045)).add(m.fur, sph(0.036), M4(0, 0, this.LF - 0.01, 0, 0, 0, 1, 0.85, 1.3)); this.gFore = fa.geos();
    const hd = new Kit().add(m.hand, box(0.08, 0.034, 0.085, 0.015), M4(0, 0, 0.048)); for (let k = 0; k < 4; k++) hd.add(m.hand, cap(0.0098, 0.03), M4((k - 1.5) * 0.017, 0, 0.1, Math.PI / 2 + 0.35)).add(m.hand, cap(0.0088, 0.022), M4((k - 1.5) * 0.017, -0.017, 0.128, Math.PI / 2 + 0.95)); hd.add(m.hand, cap(0.0105, 0.03), M4(-0.04, -0.004, 0.055, Math.PI / 2, 0, 0.6)); this.gHand = hd.geos();
  }
  unit(a, i) {
    const g = new T.Group(), team = this.teams[a.team], U = { a, i, g, status: "idle", busy: 0, ph: i * 1.7, look: V3(0, 0, 0), next: 0, from: null }; g.userData.u = U;
    inst(this.gDesk, g); const ch = inst(this.gChair); ch.position.set(0, 0, 0.66); g.add(ch); U.chair = ch;
    // ekran dokuları
    const scr = (w, h) => { const c = document.createElement("canvas"); c.width = w; c.height = h; const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 8; return [c, t]; };
    [U.cv, U.tx] = scr(768, 448); [U.cv2, U.tx2] = scr(320, 528);
    const s1 = new T.Mesh(new T.PlaneGeometry(0.765, 0.446), new T.MeshBasicMaterial({ map: U.tx, toneMapped: false })); s1.position.set(-0.17, 1.07, -0.188); g.add(s1);
    const s2 = new T.Mesh(new T.PlaneGeometry(0.31, 0.5115), new T.MeshBasicMaterial({ map: U.tx2, toneMapped: false })); s2.position.set(0.526, 1.06, -0.1385); s2.rotation.y = -0.38; g.add(s2);
    // isimlik (ajanın karşısındaki kişiye bakar) + ekran arkası amblemi
    const plate = tex(canvas(512, 112, (x, w, h) => { const gr = x.createLinearGradient(0, 0, w, 0); gr.addColorStop(0, "#292820"); gr.addColorStop(1, "#181812"); x.fillStyle = gr; x.fillRect(0, 0, w, h); x.fillStyle = team.color; x.fillRect(0, 0, 10, h); x.fillStyle = "#f7f6f3"; x.font = "700 44px system-ui,sans-serif"; x.fillText(a.name, 30, 52); x.fillStyle = "#bdb8ab"; x.font = "500 27px system-ui,sans-serif"; x.fillText(team.name + " · " + a.skill, 30, 92); }));
    const pl = new T.Mesh(new T.BoxGeometry(0.34, 0.075, 0.012), this.m.metal); pl.position.set(-0.17, 0.785, -0.4); g.add(pl); const pf = new T.Mesh(new T.PlaneGeometry(0.335, 0.072), new T.MeshStandardMaterial({ map: plate, roughness: 0.4 })); pf.position.set(-0.17, 0.785, -0.4065); pf.rotation.y = Math.PI; g.add(pf);
    U.led = new T.MeshStandardMaterial({ color: "#090907", emissive: STATUS.idle, emissiveIntensity: 1.4 });
    const ledB = new T.Mesh(new T.BoxGeometry(1.6, 0.008, 0.012), U.led); ledB.position.set(0, 0.708, -0.42); g.add(ledB); const ledF = ledB.clone(); ledF.position.z = 0.4; g.add(ledF); const tw = new T.Mesh(cyl(0.02, 0.02, 0.07, 18), U.led); tw.position.set(0.79, 0.93, -0.32); g.add(tw); const bk = new T.Mesh(new T.BoxGeometry(0.3, 0.012, 0.004), U.led); bk.position.set(-0.17, 1.07, -0.213); g.add(bk);
    // goril: hepsi siyah kapüşonlu; ekip rengi ip, bant, kulaklık ve ayakkabıda
    const shell = this.m.shell.clone(); shell.color.set(["#121214", "#1b1a18", "#0f1113", "#1f1d1a"][i % 4]); const furM = this.m.fur.clone(); furM.color.set(["#241c17", "#1b1817", "#33251b", "#2a2725"][(i * 5 + 1) % 4]); const skinM = this.m.skin.clone(); skinM.color.set(["#7a4937", "#5f3a2d", "#8a5641", "#4f342b"][(i * 3) % 4]);
    const acc = this.m.accent.clone(); acc.color.set(team.color); acc.emissive.set(team.color); acc.emissiveIntensity = 0.25; const sw = { shell, accent: acc, fur: furM, skin: skinM };
    const R = (U.r = new T.Group()); R.position.set(0, 0.52, 0.63); g.add(R); R.userData.u = U; U.sit = inst(this.gBody, new T.Group(), sw); U.up = inst(this.gBodyUp, new T.Group(), sw); U.up.visible = false; U.torso = new T.Group(); U.torso.add(U.sit, U.up); R.add(U.torso);
    U.legs = [-1, 1].map((sd) => { const L = { sd, th: inst(this.gThigh, new T.Group(), sw), sh: inst(this.gShin, new T.Group(), sw), ft: inst(this.gShoe, new T.Group(), sw) }; for (const o of [L.th, L.sh, L.ft]) { o.visible = false; R.add(o); } return L; });
    U.head = inst(this.gHead, new T.Group(), sw); U.head.position.set(0, 0.61, -0.005); if (i % 4 === 2) inst(this.gHood, U.head, sw); else { inst(this.gEars, U.head, sw); if (i % 2 === 0) inst(this.gHeadset, U.head, sw); } R.add(U.head);
    U.eyeM = this.eyeM || (this.eyeM = new T.MeshStandardMaterial({ color: "#c97a16", emissive: "#a85c08", emissiveIntensity: 0.55, roughness: 0.15 })); U.eyes = [-0.036, 0.036].map((x) => { const e = new T.Mesh(sph(0.0115, 16), U.eyeM), p = new T.Mesh(sph(0.0055, 12), this.m.visor); e.position.set(x, 0.1285, -0.1085); p.position.set(x > 0 ? -0.001 : 0.001, 0, -0.0085); e.add(p); U.head.add(e); return e; });
    U.arms = [-1, 1].map((sd) => { const A = { sd, up: inst(this.gUp, new T.Group(), sw), fo: inst(this.gFore, new T.Group(), sw), ha: inst(this.gHand, new T.Group(), sw), t: V3(0, 0, 0) }; if (sd > 0) A.ha.scale.x = -1; R.add(A.up, A.fo, A.ha); return A; });
    // etiket
    U.lab = document.createElement("button"); U.lab.type = "button"; U.lab.className = "m3-lab"; U.lab.style.setProperty("--tc", team.color); U.lab.innerHTML = `<b></b><span></span>`; U.lab.firstChild.textContent = a.name; U.lab.onclick = () => this.hooks.onPick?.(a.id);
    this.scene.add(g); return U;
  }
  /* ---------- arka ofis: camın arkasında yardımcı ekipler. 16 çalışan tek çizimle çoğaltılır; telefonu yormaz ---------- */
  buildBack(teams) {
    const s = this.scene, m = this.m, W = 21, Z0 = -8, B = 5.4, H = 4.3, zc = Z0 - B / 2, add = (g, mat, x, y, z, rx = 0, ry = 0) => { const k = new T.Mesh(g, mat); k.position.set(x, y, z); k.rotation.set(rx, ry, 0); s.add(k); return k; };
    const wall = new T.MeshStandardMaterial({ color: "#4a4539", roughness: 0.95 }), rug = new T.MeshStandardMaterial({ color: "#3a3d3a", roughness: 1, bumpMap: tex(fabric(), 12, 4, false), bumpScale: 0.5 });
    add(new T.PlaneGeometry(W, B), rug, 0, 0, zc, -Math.PI / 2); add(new T.PlaneGeometry(W, B), new T.MeshStandardMaterial({ color: "#1f1e19", roughness: 1 }), 0, H, zc, Math.PI / 2); add(new T.PlaneGeometry(W, H), wall, 0, H / 2, Z0 - B);
    for (const sd of [-1, 1]) add(new T.PlaneGeometry(B, H), wall, sd * W / 2, H / 2, zc, 0, -sd * Math.PI / 2);
    // cam bölme: çerçeve ve tek saydam yüzey
    const gl = new T.MeshPhysicalMaterial({ color: "#bcd6e8", transparent: true, opacity: 0.07, roughness: 0.12, metalness: 0, depthWrite: false });
    for (const sd of [-1, 1]) { add(new T.PlaneGeometry(6.2, 3.2), gl, sd * 7.4, 1.68, Z0 + 0.02); add(new T.BoxGeometry(6.2, 0.08, 0.1), m.metal, sd * 7.4, 0.04, Z0); add(new T.BoxGeometry(6.2, 0.07, 0.1), m.metal, sd * 7.4, 3.28, Z0); for (const x of [4.33, 7.4, 10.44]) add(new T.BoxGeometry(0.07, 3.28, 0.1), m.metal, sd * x, 1.64, Z0); }
    // çalışan: sade gövde, masa ve ekran; başlar ayrı ki kıpırdasın
    const lo = new T.MeshStandardMaterial({ color: "#5b4632", roughness: 0.6 }), tint = new T.MeshStandardMaterial({ color: "#ffffff", roughness: 0.75 }), hood = new T.MeshStandardMaterial({ color: "#1b1b1d", roughness: 0.95 }), b3 = (w, h, d) => new T.BoxGeometry(w, h, d), sp = (r) => new T.SphereGeometry(r, 14, 10), cp = (r, l) => new T.CapsuleGeometry(r, l, 3, 9);
    const k = new Kit(); k.add(lo, b3(1.34, 0.035, 0.72), M4(0, 0.73, 0)); for (const x of [-0.6, 0.6]) k.add(m.metal, b3(0.05, 0.71, 0.6), M4(x, 0.355, 0));
    k.add(m.plastic, b3(0.66, 0.4, 0.025), M4(0, 1.04, -0.18)).add(m.metal, b3(0.05, 0.16, 0.05), M4(0, 0.82, -0.2)).add(m.metal, b3(0.24, 0.012, 0.16), M4(0, 0.755, -0.19)).add(m.plastic, b3(0.42, 0.018, 0.14), M4(0, 0.757, 0.13));
    k.add(m.mug, new T.CylinderGeometry(0.036, 0.032, 0.09, 12), M4(0.45, 0.79, 0.12)).add(m.paper, b3(0.21, 0.014, 0.28), M4(-0.46, 0.755, 0.08, 0, 0.2));
    k.add(m.fabric, b3(0.48, 0.07, 0.46), M4(0, 0.455, 0.6)).add(m.fabric, b3(0.44, 0.5, 0.05), M4(0, 0.82, 0.86, 0.1)).add(m.metal, new T.CylinderGeometry(0.03, 0.03, 0.4, 8), M4(0, 0.24, 0.6)).add(m.metal, new T.CylinderGeometry(0.24, 0.26, 0.04, 10), M4(0, 0.04, 0.6));
    k.add(hood, new T.LatheGeometry([[0, 0.48], [0.17, 0.5], [0.18, 0.72], [0.2, 0.92], [0.17, 1.02], [0.08, 1.09], [0, 1.1]].map((p) => new T.Vector2(...p)), 16), M4(0, 0, 0.58, 0, 0, 0, 1.12, 1, 0.84)).add(tint, new T.TorusGeometry(0.1, 0.03, 8, 18), M4(0, 1.065, 0.58, Math.PI / 2 + 0.3)).add(tint, b3(0.24, 0.05, 0.012), M4(0, 0.86, 0.755));
    for (const x of [-1, 1]) { const ux = x * 0.235; k.add(hood, cp(0.082, 0.26), M4(x * 0.11, 0.52, 0.37, Math.PI / 2)).add(hood, cp(0.062, 0.24), M4(x * 0.12, 0.29, 0.17)).add(m.sole, b3(0.1, 0.05, 0.22), M4(x * 0.12, 0.05, 0.12)).add(hood, cp(0.056, 0.17), M4(ux, 0.87, 0.5, 0.65)).add(hood, cp(0.047, 0.17), M4(x * 0.19, 0.78, 0.31, Math.PI / 2 - 0.12, 0, x * 0.25)).add(m.hand, sp(0.043), M4(x * 0.14, 0.785, 0.17, 0, 0, 0, 1, 0.7, 1.3)); }
    const hd = new Kit(); hd.add(m.fur, sp(0.115), M4(0, 0.13, 0.012, 0, 0, 0, 0.95, 1.05, 1.05)).add(m.fur, sp(0.07), M4(0, 0.215, 0.03, 0.2, 0, 0, 0.9, 0.6, 1.1)).add(m.skin, sp(0.09), M4(0, 0.115, -0.038, 0, 0, 0, 0.9, 0.82, 0.9)).add(m.skin, sp(0.062), M4(0, 0.063, -0.098, 0, 0, 0, 1.1, 0.8, 0.94)).add(m.brow, cp(0.017, 0.07), M4(0, 0.156, -0.103, 0, 0, Math.PI / 2)).add(tint, new T.TorusGeometry(0.128, 0.011, 6, 18, Math.PI), M4(0, 0.13, 0.014));
    for (const x of [-1, 1]) hd.add(m.dark, sp(0.015), M4(x * 0.036, 0.127, -0.108)).add(m.skin, sp(0.034), M4(x * 0.12, 0.13, 0.012, 0, 0, 0, 0.35, 1.1, 0.85)).add(tint, new T.CylinderGeometry(0.036, 0.036, 0.03, 12), M4(x * 0.132, 0.125, 0.012, 0, 0, Math.PI / 2));
    const seats = [], n = teams.length * 4, grp = (geos) => geos.map(([mat, g]) => { const q = new T.InstancedMesh(g, mat, n); q.frustumCulled = false; s.add(q); return q; }), body = grp(k.geos()), head = grp(hd.geos());
    this.team = teams.map((t, i) => {
      const cx = [-8.95, -5.95, 5.95, 8.95][i], cz = -10.75, col = new T.Color(t.color), scr = canvas(320, 200, () => {}), stx = new T.CanvasTexture(scr); stx.colorSpace = T.SRGBColorSpace; const sm = new T.MeshBasicMaterial({ map: stx, toneMapped: false }), pl = [];
      for (let q = 0; q < 4; q++) { const bk = q > 1, mt = M4(cx + (q % 2 ? 0.68 : -0.68), 0, cz + (bk ? -0.38 : 0.38), 0, bk ? Math.PI : 0), id = i * 4 + q; seats.push({ mt, ph: id * 1.7 }); body.forEach((b) => { b.setMatrixAt(id, mt); if (b.material === tint) b.setColorAt(id, col); }); head.forEach((b) => b.material === tint && b.setColorAt(id, col)); const g = new T.PlaneGeometry(0.62, 0.36); g.applyMatrix4(M4(0, 1.04, -0.166)); g.applyMatrix4(mt); pl.push(g); }
      s.add(new T.Mesh(T.mergeGeometries(pl), sm));
      const sg = canvas(768, 256, () => {}), gtx = tex(sg), led = new T.MeshStandardMaterial({ color: "#000", emissive: t.color, emissiveIntensity: 1.2 }); add(new T.BoxGeometry(2.5, 0.86, 0.05), m.plastic, cx, 2.55, Z0 - B + 0.04); add(new T.PlaneGeometry(2.43, 0.81), new T.MeshBasicMaterial({ map: gtx, toneMapped: false }), cx, 2.55, Z0 - B + 0.07); add(new T.BoxGeometry(2.5, 0.025, 0.03), led, cx, 2.09, Z0 - B + 0.05); add(new T.BoxGeometry(2.3, 0.02, 1), new T.MeshStandardMaterial({ color: "#000", emissive: "#fff1dc", emissiveIntensity: 1.1 }), cx, H - 0.02, cz);
      const hit = new T.Mesh(b3(2.8, 3, 3.6), sm); hit.position.set(cx, 1.5, cz); hit.visible = false; hit.userData.u = { a: { id: t.id } }; s.add(hit); hit.updateMatrixWorld();
      const U = { a: t, back: true, to: { x: cx, z: cz, r: 0 }, scr, stx, sg, gtx, led, hit, lab: document.createElement("button") }; U.lab.type = "button"; U.lab.className = "m3-lab bk"; U.lab.style.setProperty("--tc", t.color); U.lab.innerHTML = "<b></b><span></span>"; U.lab.firstChild.textContent = t.name; U.lab.onclick = () => this.hooks.onPick?.(t.id); return U;
    });
    const im = head[0].instanceMatrix; head.forEach((h) => (h.instanceMatrix = im)); this.staff = { seats, im, o: new T.Matrix4() }; this.nod(0); this.team.forEach((u) => this.backSay(u.a.id, "idle", ""));
  }
  nod(t) {      // başlar yavaşça ekrana, yandakine ve klavyeye bakar
    const { seats, im, o } = this.staff, tr = (this.nt = this.nt || new T.Matrix4()); seats.forEach((q, i) => { const y = Math.max(-0.7, Math.min(0.7, Math.sin(t * 0.37 + q.ph) * 1.6 * (Math.sin(t * 0.13 + q.ph * 2) > 0.45 ? 1 : 0.12))), x = -0.04 + Math.sin(t * 0.61 + q.ph) * 0.08; o.multiplyMatrices(q.mt, tr.makeRotationFromEuler(this.ne = (this.ne || new T.Euler()).set(x, y, 0)).setPosition(0, 1.06, 0.555)); o.toArray(im.array, i * 16); }); im.needsUpdate = true;
  }
  backBy(id) { return this.team?.find((u) => u.a.id === id); }
  backSay(id, st, txt) {      // ekip tabelası, masalardaki ekranlar ve etiket
    const u = this.backBy(id); if (!u) return; const c = STATUS[st] || STATUS.idle, x = u.sg.getContext("2d"); u.led.emissive.set(st === "idle" ? u.a.color : c); u.lab.dataset.st = st; u.lab.lastChild.textContent = txt || "";
    x.fillStyle = "#12110c"; x.fillRect(0, 0, 768, 256); x.fillStyle = u.a.color; x.fillRect(0, 0, 14, 256); x.fillStyle = "#f4f2eb"; x.font = "900 84px 'Big Shoulders',system-ui,sans-serif"; x.fillText(u.a.name, 44, 96, 540); x.textAlign = "right"; x.fillStyle = u.a.color; x.fillText(String(u.a.count), 740, 96); x.textAlign = "left"; x.fillStyle = st === "idle" ? "#bdb8ab" : c; x.font = "600 36px system-ui,sans-serif"; const ws = (txt || u.a.role).split(" "); let l = "", y = 160, n = 0; for (const w of ws) { if (x.measureText(l + w).width > 690) { x.fillText(l, 44, y); y += 46; l = ""; if (++n > 1) break; } l += w + " "; } if (n < 2) x.fillText(l, 44, y); u.gtx.needsUpdate = true;
    const z = u.scr.getContext("2d"), s0 = id.length * 7 + (txt || "").length; z.fillStyle = "#0e1210"; z.fillRect(0, 0, 320, 200); z.strokeStyle = "#26302c"; for (let g = 1; g < 5; g++) { z.beginPath(); z.moveTo(0, g * 40); z.lineTo(320, g * 40); z.stroke(); } z.fillStyle = u.a.color; z.font = "700 20px system-ui,sans-serif"; z.fillText(u.a.name, 12, 28); z.lineWidth = 4; [u.a.color, "#5f6d67"].forEach((q, j) => { z.strokeStyle = q; z.beginPath(); for (let k = 0; k <= 320; k += 8) z.lineTo(k, 115 + j * 30 + Math.sin(k * 0.03 + s0 + j) * 24 + Math.sin(k * 0.11 + s0 * 2) * 9); z.stroke(); }); u.stx.needsUpdate = true;
  }
  by(id) { return this.units.find((u) => u.a.id === id); }

  /* ---------- düzen: gruplar -> adalar. Aynı gruptaki masalar yan yana / sırt sırta birleşir ---------- */
  layout(groups, instant) {
    this.units.forEach((u) => this.seat(u));
    const isl = groups.map((ids) => {
      const n = ids.length, two = n > 2, cols = two ? Math.ceil(n / 2) : n, pos = ids.map((id, k) => { const back = two && k >= cols, c = back ? k - cols : k, cn = back ? n - cols : cols; return { id, x: (c - (cn - 1) / 2) * DESK_W, z: two ? (back ? -DESK_D / 2 : DESK_D / 2) : 0, r: back ? Math.PI : 0 }; });
      return { pos, w: cols * DESK_W, d: two ? 4.05 : 2.5, single: n === 1 };
    });
    // adaları satırlara yerleştir
    const rows = [], maxW = 15.4, singles = isl.every((x) => x.single); let cur = null;
    isl.forEach((x) => { const gap = singles ? 1.75 : 1.3; if (!cur || cur.w + gap + x.w > maxW || (singles && cur.it.length === 4)) rows.push((cur = { it: [], w: -gap, d: 0, gap })); cur.it.push(x); cur.w += gap + x.w; cur.d = Math.max(cur.d, x.d); });
    const tot = rows.reduce((s, r) => s + r.d, 0) + (rows.length - 1) * 0.35, squeeze = Math.min(1, 11.6 / tot); let z = -(tot * squeeze) / 2 + 0.2;
    rows.forEach((r) => { let x = -r.w / 2; const cz = z + (r.d * squeeze) / 2; r.it.forEach((it) => { const cx = x + it.w / 2, yaw = it.single ? (cx < 0 ? 0.42 : -0.42) : 0; it.pos.forEach((p) => { const u = this.by(p.id), c = Math.cos(yaw), s = Math.sin(yaw); const to = { x: cx + p.x * c + p.z * s, z: cz - p.x * s + p.z * c, r: p.r + yaw }; if (instant || !u.to) { u.g.position.set(to.x, 0, to.z); u.g.rotation.y = to.r; u.from = null; } else u.from = { x: u.g.position.x, z: u.g.position.z, r: u.g.rotation.y, t: 0, d: 1.1 + Math.random() * 0.35 }; u.to = to; }); x += it.w + r.gap; }); z += (r.d + 0.35) * squeeze; });
    this.r.shadowMap.needsUpdate = true; this.shadowT = 2;
  }

  /* ---------- kamera ---------- */
  goto(p, t, d = 1.3) { this.trk = null;  this.cam = { p0: this.camera.position.clone(), t0: this.ctl.target.clone(), p, t, k: 0, d: this.reduced ? 0.01 : d }; }
  home(now) {      // bütün masalar kadraja sığana kadar geri çekil
    this.sel = this.eye = null; const pts = []; let x0 = 99, x1 = -99, z0 = 99, z1 = -99; this.units.forEach((u) => { const c = u.to || { x: 0, z: 0 }; x0 = Math.min(x0, c.x); x1 = Math.max(x1, c.x); z0 = Math.min(z0, c.z); z1 = Math.max(z1, c.z); for (const a of [-0.95, 0.95]) for (const b of [-0.95, 0.95]) pts.push(V3(c.x + a, 0, c.z + b), V3(c.x + a, 1.75, c.z + b)); });
    const cam = this.camera.clone(), dir = V3(0.36, 0.5, 0.92).normalize(), t = V3((x0 + x1) / 2, 0.85, (z0 + z1) / 2 - 0.5), v = V3(0, 0, 0); let k = 5;
    for (; k < 30; k += 0.25) { cam.position.copy(t).addScaledVector(dir, k); cam.lookAt(t); cam.updateMatrixWorld(); let a = 9, b = -9, m = 0; pts.forEach((q) => { v.copy(q).project(cam); a = Math.min(a, v.y); b = Math.max(b, v.y); m = Math.max(m, Math.abs(v.x)); }); if (m < 0.95 && b - a < 1.42) { const up = V3(0, 1, 0).applyQuaternion(cam.quaternion).multiplyScalar(((a + b) / 2 + 0.02) * k * Math.tan((cam.fov * Math.PI) / 360)); t.add(up); cam.position.add(up); break; } }
    const p = cam.position.clone(); if (now) { this.cam = null; this.camera.position.copy(p); this.ctl.target.copy(t); this.ctl.update(); } else this.goto(p, t);
  }
  backView() { this.eye = null; this.sel = "b"; this.goto(V3(-10.1, 2.6, -8.3), V3(-0.5, 0.95, -11.9)); }
  focus(id, close) {      // omuz üstünden ekrana ya da ajana 3/4 açı
    const b = this.backBy(id); if (b) { const sd = b.to.x < 0 ? 1 : -1, nar = (this.camera.aspect || 1.7) < 1.3 ? 0.25 : 0; this.sel = id; this.eye = null; return this.goto(V3(b.to.x + sd * 1.35, 2.3, -7.75 + nar), V3(b.to.x, 1.62, -11.4)); }
    const u = this.by(id); if (!u) return; this.sel = id; this.lens(u); if (u.w && !close) { this.goto(V3(u.r.position.x - Math.sin(u.r.rotation.y) * 2.3 + 0.5, 1.75, u.r.position.z - Math.cos(u.r.rotation.y) * 2.3), u.r.position.clone().setY(1.2), 0.8); this.trk = u; this.eye = null; return; } const f = u.to || { x: 0, z: 0, r: 0 }, w = (x, y, z) => V3(x, y, z).applyMatrix4(M4(f.x, 0, f.z, 0, f.r)); const nar = (this.camera.aspect || 1.7) < 1 ? 1.45 : 1;
    this.eye = close ? id : null; close ? this.goto(w(-0.17, 1.16, (this.camera.aspect || 1.7) < 1 ? 1.15 : 0.62), w(-0.17, 1.04, -0.2)) : this.goto(w(-1.35 * nar, 1.78, 1.55 * nar), w(0.02, 0.98, 0.15));
  }
  wallView() { this.eye = null; this.goto(V3(0, 2.3, (this.camera.aspect || 1.7) < 1 ? 5 : -1.2), V3(0, 2.15, -7.9)); }

  setStatus(id, st) { const u = this.by(id); if (!u) return; u.status = st; u.led.emissive.set(STATUS[st] || STATUS.idle); u.led.emissiveIntensity = st === "idle" ? 0.9 : 2.2; u.lab.dataset.st = st; }
  setActive(id) { this.active = id; const u = this.by(id); this.units.forEach((x) => x.lab.classList.toggle("on", x === u)); if (u) { this.spot.intensity = 26; this.spot.position.set(u.to.x, 4.1, u.to.z + 0.4); this.spot.target.position.set(u.to.x, 0.7, u.to.z); u.look.set(0, 0, 0); } else this.spot.intensity = 0; }
  label(id, txt) { const u = this.by(id); if (u) u.lab.lastChild.textContent = txt || ""; }
  /* iş teslimi: ajan kalkar, evrakı sıradaki masaya elden götürür */
  pass(a, b) { const A = this.by(a), B = this.by(b); if (A && B) this.walk(A, { u: B, carry: "paper" }); }
  screens(id) { const u = this.by(id); if (u) { u.tx.needsUpdate = true; u.tx2.needsUpdate = true; } }

  pointer() {
    const ray = new T.Raycaster(), p = new T.Vector2(); let dn = null;
    const hit = (e) => { const r = this.el.getBoundingClientRect(); p.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1); ray.setFromCamera(p, this.camera); const h = ray.intersectObjects([...this.units.map((u) => u.g), ...this.units.filter((u) => u.w).map((u) => u.r), this.wallMesh, ...(this.team || []).map((u) => u.hit)], true)[0]; if (!h) return null; if (h.object === this.wallMesh) return "#wall"; let o = h.object; while (o && !o.userData.u) o = o.parent; return o ? o.userData.u.a.id : null; };
    this.el.addEventListener("pointerdown", (e) => { dn = [e.clientX, e.clientY, e.timeStamp]; });
    this.el.addEventListener("pointerup", (e) => { if (!dn || Math.hypot(e.clientX - dn[0], e.clientY - dn[1]) > 6 || e.timeStamp - dn[2] > 500) return; const h = hit(e); if (h === "#wall") this.wallView(); else if (h) this.hooks.onPick?.(h); });
    let last = 0; this.el.addEventListener("pointermove", (e) => { if (e.buttons || e.timeStamp - last < 90) return; last = e.timeStamp; this.el.style.cursor = hit(e) ? "pointer" : "grab"; });
  }

  mount(host, labels) { this.host = host; this.labHost = labels; host.prepend(this.el); this.units.forEach((u) => labels.append(u.lab)); this.team?.forEach((u) => labels.append(u.lab)); this.size(); if (!this.ro) this.ro = new ResizeObserver(() => this.size()); this.ro.disconnect(); this.ro.observe(host); this.r.shadowMap.needsUpdate = true; this.shadowT = 1; this.last = 0; cancelAnimationFrame(this.raf); const f = (t) => { if (!this.el.isConnected || this.host !== host) return; this.raf = requestAnimationFrame(f); if (!document.hidden) this.frame(t); }; this.raf = requestAnimationFrame(f); }
  size() { const w = this.host.clientWidth, h = this.host.clientHeight; if (!w || !h) return; this.w = w; this.h = h; const dpr = Math.min(devicePixelRatio || 1, [0.9, 1.35, 2][this.q]); this.r.setPixelRatio(dpr); this.r.setSize(w, h); this.comp.setPixelRatio(dpr); this.comp.setSize(w, h); const pa = this.camera.aspect; this.camera.aspect = w / h; this.camera.fov = w / h < 1 ? 52 : 42; this.camera.updateProjectionMatrix(); if (!this.sel && this.units.length && Math.abs(pa - w / h) > 0.05) this.home(true); }
  setQuality(q) { this.q = q; this.qLock = true; this.bloom.enabled = q > 0; this.size(); }

  arm(A, tx, ty, tz) {      // iki kemikli ters kinematik; hedef R uzayında
    const S = V3(A.sd * 0.212, 0.462, 0), H = V3(tx, ty, tz), d = H.clone().sub(S), L = Math.min(d.length(), this.LU + this.LF - 0.004); d.normalize(); H.copy(S).addScaledVector(d, L);
    const a = (this.LU * this.LU - this.LF * this.LF + L * L) / (2 * L), hh = Math.sqrt(Math.max(0, this.LU * this.LU - a * a)), pole = V3(A.sd * 0.55, -1, 0.25); pole.addScaledVector(d, -pole.dot(d)).normalize(); const E = S.clone().addScaledVector(d, a).addScaledVector(pole, hh);
    const aim = (o, f, t) => { o.position.copy(f); o.quaternion.setFromUnitVectors(V3(0, 0, 1), t.clone().sub(f).normalize()); }; aim(A.up, S, E); aim(A.fo, E, H); A.ha.position.copy(H); A.ha.rotation.set(0.12, Math.PI + A.sd * 0.12, 0);
  }
  /* kabartma hesabı kenar piksellerinde bozuk sayı üretebiliyor; tek böyle piksel parlama efektiyle bütün ekranı beyazlatır */
  safe() {
    const seen = new Set(); this.scene.traverse((o) => [].concat(o.material || []).forEach((m) => { if (seen.has(m) || !/Standard|Physical/.test(m.type)) return; seen.add(m); m.onBeforeCompile = (s) => {
      s.fragmentShader = s.fragmentShader.replace("#include <normal_fragment_maps>", "#include <normal_fragment_maps>\n{ float nn = dot(normal, normal); if (!(nn > 0.5 && nn < 2.0)) normal = nonPerturbedNormal; }")
        .replace("#include <opaque_fragment>", "#include <opaque_fragment>\n{ float mx = gl_FragColor.r + gl_FragColor.g + gl_FragColor.b; if (!(mx >= 0.0)) gl_FragColor.rgb = vec3(0.0); else if (mx > 24.0) gl_FragColor.rgb *= 24.0 / mx; }"); }; m.customProgramCacheKey = () => "safe"; m.needsUpdate = true; }));
  }
  /* ---------- yürüyen ajanlar ---------- */
  coffeeBar() {
    const s = this.scene, m = this.m, k = new Kit(), X = 9.75, Z = 2.6;
    k.add(m.wood, box(0.62, 0.04, 2.1, 0.012), M4(X, 0.93, Z)).add(m.metal, box(0.56, 0.9, 2, 0.01), M4(X, 0.46, Z));
    k.add(m.plastic, box(0.36, 0.4, 0.3, 0.03), M4(X + 0.05, 1.15, Z - 0.45)).add(m.chrome, box(0.3, 0.05, 0.24, 0.01), M4(X - 0.06, 0.97, Z - 0.45)).add(m.chrome, cyl(0.016, 0.016, 0.07), M4(X - 0.12, 1.2, Z - 0.45));
    this.gMug = [[0, 0], [0.036, 0], [0.04, 0.095], [0.036, 0.095], [0.033, 0.01], [0, 0.01]].map((p) => new T.Vector2(...p)); const mug = () => new T.LatheGeometry(this.gMug, 24);
    for (let i = 0; i < 6; i++) k.add(m.mug, mug(), M4(X - 0.12 + (i % 2) * 0.13, 0.95, Z + 0.15 + (i >> 1) * 0.14));
    k.geos().forEach(([mat, g]) => { const q = new T.Mesh(g, mat); q.castShadow = q.receiveShadow = true; s.add(q); });
    this.props = { paper: () => new T.Mesh(new T.BoxGeometry(0.21, 0.004, 0.297), this.m.sheet || (this.m.sheet = new T.MeshStandardMaterial({ color: "#efece4", roughness: 0.85 }))), mug: () => new T.Mesh(mug(), m.mug) };
  }
  local(u, x, z) { const c = Math.cos(u.to.r), s = Math.sin(u.to.r); return { x: u.to.x + x * c + z * s, z: u.to.z - x * s + z * c }; }
  /* yer haritası: masalar ve sandalyeler dolu, gerisi serbest (0,25 m kareler) */
  grid(skip) {
    const G = { c: 0.25, w: 84, h: 64, b: new Uint8Array(84 * 64) }, R = 0.25;
    for (let j = 0; j < G.h; j++) for (let i = 0; i < G.w; i++) {
      const x = -10.5 + (i + 0.5) * G.c, z = -8 + (j + 0.5) * G.c; let bad = Math.abs(x) > 10 || Math.abs(z) > 7.5 || (x > 9.2 && z > 1.3 && z < 3.9) || (Math.abs(x) > 9.2 && z > 5.9) || (z < -6.8 && Math.abs(Math.abs(x) - 4.25) < 0.55);
      for (const u of this.units) { if (bad) break; const dx = x - u.to.x, dz = z - u.to.z, c = Math.cos(u.to.r), s = Math.sin(u.to.r), lx = dx * c - dz * s, lz = dx * s + dz * c; bad = (Math.abs(lx) < DESK_W / 2 + R && Math.abs(lz) < DESK_D / 2 + R) || (u !== skip && Math.abs(lx) < 0.3 + R && lz > 0.3 && lz < 0.98 + R); }
      G.b[j * G.w + i] = bad ? 1 : 0;
    }
    return G;
  }
  route(G, a, b) {
    const { w, h, c } = G, ix = (p) => [Math.max(0, Math.min(w - 1, Math.floor((p.x + 10.5) / c))), Math.max(0, Math.min(h - 1, Math.floor((p.z + 8) / c)))];
    const free = (p) => { const [i, j] = ix(p); let best = -1, bd = 1e9; for (let y = Math.max(0, j - 7); y <= Math.min(h - 1, j + 7); y++) for (let x = Math.max(0, i - 7); x <= Math.min(w - 1, i + 7); x++) if (!G.b[y * w + x]) { const d = (x - i) ** 2 + (y - j) ** 2; if (d < bd) { bd = d; best = y * w + x; } } return best; };
    const S = free(a), E = free(b); if (S < 0 || E < 0) return null; const g = new Float32Array(w * h).fill(1e9), from = new Int32Array(w * h).fill(-1), done = new Uint8Array(w * h), open = [S], ex = E % w, ey = (E / w) | 0, H = (n) => Math.hypot((n % w) - ex, ((n / w) | 0) - ey); g[S] = 0;
    while (open.length) {
      let k = 0; for (let q = 1; q < open.length; q++) if (g[open[q]] + H(open[q]) < g[open[k]] + H(open[k])) k = q; const n = open.splice(k, 1)[0]; if (n === E) break; if (done[n]) continue; done[n] = 1; const x = n % w, y = (n / w) | 0;
      for (let dy = -1; dy < 2; dy++) for (let dx = -1; dx < 2; dx++) { if (!dx && !dy) continue; const X = x + dx, Y = y + dy, m = Y * w + X; if (X < 0 || Y < 0 || X >= w || Y >= h || G.b[m] || done[m] || (dx && dy && (G.b[y * w + X] || G.b[Y * w + x]))) continue; const d = g[n] + (dx && dy ? 1.414 : 1); if (d < g[m]) { g[m] = d; from[m] = n; open.push(m); } }
    }
    if (g[E] > 1e8) return null; const cell = [], P = (n) => ({ x: -10.5 + ((n % w) + 0.5) * c, z: -8 + (((n / w) | 0) + 0.5) * c }); for (let n = E; n >= 0; n = from[n]) cell.unshift(P(n));
    const see = (p, q) => { const L = Math.hypot(q.x - p.x, q.z - p.z), n = Math.ceil(L / 0.1); for (let i = 1; i < n; i++) { const [X, Y] = ix({ x: p.x + ((q.x - p.x) * i) / n, z: p.z + ((q.z - p.z) * i) / n }); if (G.b[Y * w + X]) return false; } return true; };
    const out = [a, cell[0]]; let i = 0; while (i < cell.length - 1) { let j = cell.length - 1; while (j > i + 1 && !see(cell[i], cell[j])) j--; out.push(cell[j]); i = j; } out.push(b); return out;
  }
  /* hedef: { u: ajan } | { spot: "kahve" | "duvar" } */
  walk(u, to) {
    if (this.reduced || !u?.to || u.w || u.from || this.sel === u.a.id || (to.u && (to.u === u || to.u.w)) || this.units.filter((x) => x.w).length >= (this.q > 1 ? 4 : 2)) return false;
    const sd = to.u && this.local(u, 1, 0) && (to.u.to.x - u.to.x) * Math.cos(u.to.r) - (to.u.to.z - u.to.z) * Math.sin(u.to.r) < 0 ? -1 : 1, G = this.grid(u), exit = this.local(u, sd * 0.56, 0.98); let end, face;
    if (to.u) { const opt = [-0.66, 0.66].map((x) => this.local(to.u, x, 0.92)).sort((a, b) => Math.hypot(a.x - exit.x, a.z - exit.z) - Math.hypot(b.x - exit.x, b.z - exit.z)); end = opt[0]; face = this.local(to.u, 0, 0.45); }
    else if (to.spot === "kahve") { end = { x: 9, z: 2.15 }; face = { x: 10, z: 2.15 }; } else { end = { x: (rnd() - 0.5) * 5, z: -5.9 }; face = { x: end.x * 0.7, z: -8 }; }
    const path = this.route(G, exit, end); if (!path) return false;
    const w = (u.w = { to, sd, st: "kalk", t: 0, path: [this.local(u, 0, 0.74), ...path], i: 0, ph: 0, v: 0, face, yaw: u.to.r, arm: [V3(0, 0, 0), V3(0, 0, 0)], prop: null });
    u.lp = null; this.scene.attach(u.r); u.sit.visible = false; u.up.visible = true; u.legs.forEach((L) => (L.th.visible = L.sh.visible = L.ft.visible = true)); u.arms.forEach((A, k) => w.arm[k].copy(A.t)); if (to.carry) this.give(u, to.carry); this.hooks.onWalk?.(u.a, to); return true;
  }
  give(u, k) { const w = u.w; if (w.prop) u.r.remove(w.prop); w.prop = k ? this.props[k]() : null; w.kind = k; if (w.prop) { w.prop.castShadow = true; u.r.add(w.prop); } }
  seat(u) { if (!u.w) return; this.give(u, null); u.w = null; u.g.add(u.r); u.r.position.set(0, 0.52, 0.63); u.r.rotation.set(0, 0, 0); u.torso.rotation.set(0, 0, 0); u.torso.position.set(0, 0, 0); u.chair.position.z = 0.66; u.chair.rotation.y = 0; u.sit.visible = true; u.up.visible = false; u.legs.forEach((L) => (L.th.visible = L.sh.visible = L.ft.visible = false)); this.shadowT = 0.3; }
  leg(L, y, z, toe) {      // iki kemikli bacak: diz hep öne kırılır; y,z ayak bileği (R uzayında)
    const S = V3(L.sd * 0.1, -0.02, 0), H = V3(L.sd * 0.092, y, z), d = H.clone().sub(S), D = Math.min(d.length(), this.TH + this.SH - 0.003); d.normalize(); H.copy(S).addScaledVector(d, D);
    const a = (this.TH * this.TH - this.SH * this.SH + D * D) / (2 * D), hh = Math.sqrt(Math.max(0, this.TH * this.TH - a * a)), pole = V3(L.sd * 0.1, 0, -1); pole.addScaledVector(d, -pole.dot(d)).normalize(); const K = S.clone().addScaledVector(d, a).addScaledVector(pole, hh), aim = (o, f, t) => { o.position.copy(f); o.quaternion.setFromUnitVectors(V3(0, 0, 1), t.clone().sub(f).normalize()); };
    aim(L.th, S, K); aim(L.sh, K, H); L.ft.position.copy(H); L.ft.rotation.set(toe, 0, 0);
  }
  /* duruş: k 0 = otururken, 1 = ayakta; adım boyu yola kilitli olduğu için ayak kaymaz */
  pose(u, k, dt, t) {
    const w = u.w, R = u.r, go = Math.min(1, w.v / 0.9), AN = 0.085, C = 1.06, ST = 0.62, HIP = 0.52 + (0.925 - 0.03 * go - 0.52) * k; let bob = 0;
    if (k >= 1) bob = -Math.cos(w.ph * Math.PI * 4) * 0.02 * go; const y0 = (R.position.y = HIP + bob);
    u.legs.forEach((L) => { const p = (w.ph + (L.sd > 0 ? 0.5 : 0)) % 1; let z = 0, y = 0, toe = 0; if (p < ST) { z = -C * ST * (0.5 - p / ST); toe = p < 0.1 ? 0.28 * (1 - p / 0.1) : p > 0.48 ? -0.55 * ((p - 0.48) / 0.14) : 0; if (p > 0.48) y = 0.05 * ((p - 0.48) / 0.14); } else { const q = (p - ST) / (1 - ST), e = q * q * (3 - 2 * q); z = C * ST * (0.5 - e); y = 0.05 * (1 - q) + Math.sin(q * Math.PI) * 0.085; toe = -0.55 * (1 - q) * (1 - q) + 0.28 * q; }
      const g = go * (k < 1 ? 0 : 1); this.leg(L, AN - y0 + y * g, z * g + (1 - k) * -0.43, toe * g); });
    const sw = Math.sin(w.ph * Math.PI * 2) * go, lean = (1 - k) * k * 1.7; u.torso.rotation.set(-0.045 - 0.05 * go - lean * 0.6, sw * 0.09, Math.sin(w.ph * Math.PI * 2 + 0.6) * 0.022 * go); const hz = Math.sin(u.torso.rotation.x) * 0.6;
    if (t > u.next) { u.next = t + 1.2 + Math.random() * 2.6; u.goal = V3((Math.random() - 0.6) * 0.16, w.st === "konus" ? (Math.random() - 0.5) * 0.3 : (Math.random() - 0.5) * 0.9, 0); }
    if (u.goal) u.look.lerp(u.goal, 1 - Math.exp(-dt * 4)); const nod = w.st === "konus" ? Math.max(0, Math.sin(t * 5.2 + u.ph)) * 0.07 * (Math.sin(t * 0.9) > 0 ? 1 : 0) : 0; u.head.position.set(0, 0.61 + bob * 0.3, hz - 0.005); u.head.rotation.set(u.look.x - nod - lean * 0.3, u.look.y - sw * 0.06, 0);
    const bl = (t + u.ph) % 4.3 < 0.11 ? 0.12 : 1; u.eyes.forEach((e) => (e.scale.y = bl));
    u.arms.forEach((A, n) => { const s = A.sd, q = w.arm[n], mug = w.kind === "mug", pap = w.kind === "paper"; let x = s * 0.25, y = -0.05 + Math.abs(sw) * 0.05, z = -0.02 + s * sw * 0.23;
      if (pap && k > 0.5) { x = s * 0.1; y = 0.22; z = -0.32; if (w.st === "konus") z = -0.4; } else if (mug && s > 0) { const sip = w.st === "konus" ? Math.max(0, Math.sin(w.t * 1.7 - 0.6)) : 0; x = 0.17 - sip * 0.12; y = 0.2 + sip * 0.3; z = -0.29 + sip * 0.07; } else if (w.st === "konus" && !w.kind) { x = s * 0.2; y = 0.16 + Math.sin(t * 2.3 + s) * 0.05; z = -0.22 - Math.max(0, Math.sin(t * 1.7 + s * 2)) * 0.08; }
      if (k < 1) { x += (s * 0.16 - x) * (1 - k); y += (0.22 - y) * (1 - k); z += (-0.3 - z) * (1 - k); } q.lerp(V3(x, y, z), 1 - Math.exp(-dt * 11)); this.arm(A, q.x, q.y, q.z + hz * 0.7); A.t.copy(q); if (w.prop) { if (pap && s > 0) { w.prop.position.set(0, q.y + 0.035, q.z - 0.05); w.prop.rotation.set(0.5, 0, 0); } else if (mug && s > 0) w.prop.position.set(q.x - 0.03, q.y - 0.01, q.z - 0.09); } });
  }
  walkers(t, dt) {
    const on = this.units.filter((u) => u.w), turn = (w, y, sp) => { const d = ((y - w.yaw + Math.PI) % (Math.PI * 2) + Math.PI * 2) % (Math.PI * 2) - Math.PI; w.yaw += d * (1 - Math.exp(-dt * sp)); return Math.abs(d); };
    for (const u of on) {
      const w = u.w, R = u.r; w.t += dt;
      if (w.st === "kalk" || w.st === "otur") {      // sandalyeyi iter, kalkar; dönüşte tersi
        const k0 = Math.min(1, w.t / (w.st === "kalk" ? 0.95 : 1.05)), k = w.st === "kalk" ? ease(k0) : 1 - ease(k0), p = this.local(u, 0, 0.63 + 0.11 * k); R.position.x = p.x; R.position.z = p.z; w.yaw = u.to.r; w.v = 0; u.chair.position.z = 0.66 + 0.36 * k; R.rotation.y = w.yaw; this.pose(u, k, dt, t);
        if (k0 >= 1) { if (w.st === "otur") { this.seat(u); continue; } w.st = "git"; w.t = 0; }
        continue;
      }
      if (w.st === "yerles") { w.v = Math.max(0, w.v - dt * 3); if (turn(w, u.to.r, 7) < 0.1) { w.st = "otur"; w.t = 0; } R.rotation.y = w.yaw; this.pose(u, 1, dt, t); continue; }
      if (w.st === "konus") {
        w.v = Math.max(0, w.v - dt * 3); if (turn(w, Math.atan2(-(w.face.x - R.position.x), -(w.face.z - R.position.z)), 6) < 0.1 && w.to.u && !w.to.u.w) { const a = Math.atan2(-(R.position.x - w.to.u.to.x), -(R.position.z - w.to.u.to.z)) - w.to.u.to.r, y = ((a + Math.PI) % (Math.PI * 2) + Math.PI * 2) % (Math.PI * 2) - Math.PI; w.to.u.goal = V3(0.1, Math.max(-1, Math.min(1, y)), 0); w.to.u.next = t + 0.5; }
        if (w.kind === "paper" && w.t > 1.3) this.give(u, null); if (w.to.spot === "kahve" && !w.kind && w.t > 1.2) this.give(u, "mug");
        if (w.t > (w.to.spot === "kahve" ? 5.4 : w.to.u ? 3.4 : 4.6)) { const back = this.route(this.grid(u), { x: R.position.x, z: R.position.z }, this.local(u, w.sd * 0.56, 0.98)); if (!back) { this.seat(u); continue; } w.path = [...back, this.local(u, 0, 0.74)]; w.i = 0; w.st = "don"; w.t = 0; }
        R.rotation.y = w.yaw; this.pose(u, 1, dt, t); continue;
      }
      // yürü: yolun az ilerisine bakar, köşeleri yuvarlar
      while (w.i < w.path.length - 1 && Math.hypot(w.path[w.i].x - R.position.x, w.path[w.i].z - R.position.z) < (w.i >= w.path.length - 2 ? 0.1 : 0.24)) w.i++;
      const g = w.path[w.i], last = w.i === w.path.length - 1, dx = g.x - R.position.x, dz = g.z - R.position.z, L = Math.hypot(dx, dz), off = turn(w, Math.atan2(-dx, -dz), 7), want = (off > 1.1 ? 0.15 : 1.12) * (last ? Math.min(1, 0.25 + L * 1.4) : 1); w.v += Math.max(-dt * 3, Math.min(dt * 2.2, want - w.v));
      const m = Math.min(L, w.v * dt); if (L > 1e-4) { R.position.x += (dx / L) * m; R.position.z += (dz / L) * m; } w.ph = (w.ph + m / 1.06) % 1;
      for (const o of on) if (o !== u && o.w && !["kalk", "otur"].includes(o.w.st)) { const ax = R.position.x - o.r.position.x, az = R.position.z - o.r.position.z, D = Math.hypot(ax, az) || 1; if (D < 0.8) { const f = ((0.8 - D) * dt * 3.2) / D; R.position.x += (ax - az * 0.6) * f; R.position.z += (az + ax * 0.6) * f; } }
      R.rotation.y = w.yaw; this.pose(u, 1, dt, t);
      if (last && L < 0.07) { if (w.st === "git") { w.st = "konus"; w.t = 0; } else { w.st = "yerles"; w.t = 0; if (w.kind) this.give(u, null); } }
    }
    if (on.length) { this.sf = (this.sf || 0) + 1; if (this.sf % (this.q > 1 ? 2 : 5) === 0) this.r.shadowMap.needsUpdate = true; }
    if (t > (this.nw || 1.2) && !this.reduced) {      // ofis kendi hayatını yaşar: kahve, duvar ekranı, komşu masa
      this.nw = t + 2.6 + Math.random() * 3.2; const f = this.units.filter((u) => !u.w && this.active !== u.a.id && u.status !== "work"), u = f[(Math.random() * f.length) | 0], r = Math.random(); if (u) { const o = f.filter((x) => x !== u); r < 0.3 && !on.some((x) => x.w?.to.spot === "kahve") ? this.walk(u, { spot: "kahve" }) : r < 0.45 && !on.some((x) => x.w?.to.spot === "duvar") ? this.walk(u, { spot: "duvar" }) : o.length && this.walk(u, { u: o[(Math.random() * o.length) | 0], carry: Math.random() < 0.6 ? "paper" : null }); }
    }
  }
  /* ---------- mercek: odak çekme ve pozlama, telefon kamerası gibi ---------- */
  lens(u, dark) { this.ex = this.reduced ? 1 : dark ? 0.28 : 1.75; this.fo = this.reduced ? 0 : 1; this.hooks.onFocus?.(u || null); }
  expo(dt) {
    if (this.ex == null) return; this.ex += (1 - this.ex) * (1 - Math.exp(-dt * 3.1)); this.fo = Math.max(0, this.fo - dt / 0.8); if (Math.abs(this.ex - 1) < 0.004 && !this.fo) this.ex = 1; this.r.toneMappingExposure = this.ex;
    const b = this.fo > 0 ? (0.5 - 0.5 * Math.cos(this.fo * Math.PI)) * 9 + (this.fo < 0.35 ? Math.sin((this.fo / 0.35) * Math.PI) * 1.6 : 0) : 0, f = b > 0.15 ? `blur(${b.toFixed(1)}px)` : ""; if (this.el.style.filter !== f) this.el.style.filter = f; if (this.ex === 1 && !f) this.ex = null;
  }
  screen(u) { const v = u.r.getWorldPosition(V3(0, 0, 0)); v.y += 0.75; v.project(this.camera); return v.z < 1 ? { x: ((v.x + 1) / 2) * this.w, y: ((1 - v.y) / 2) * this.h } : null; }
  /* ---------- giriş ekranı: kamera kendi kendine çekim yapar ---------- */
  setCine(on) { this.cine = on ? { k: -1, end: 0 } : null; this.ctl.enabled = !on; this.sel = this.eye = this.trk = null; this.el.style.pointerEvents = on ? "none" : ""; if (!on) this.el.style.filter = ""; }
  shoot(t, dt) {
    const c = this.cine, cam = this.camera, nar = cam.aspect < 1.1; c.t = (c.t || 0) + dt;
    if (c.t > c.end || (c.kind === "takip" && !c.u.w)) {
      c.k++; c.t = 0; const wk = this.units.filter((u) => u.w && u.w.st === "git"), sit = this.units.filter((u) => !u.w); c.kind = c.k % 4 === 0 ? "genis" : c.k % 2 && wk.length ? "takip" : c.k % 4 === 2 || !sit.length ? "ofis" : "yakin";
      c.u = c.kind === "takip" ? wk[(rnd() * wk.length) | 0] : c.kind === "yakin" ? sit[(rnd() * sit.length) | 0] : null; c.end = c.kind === "takip" ? 7 : c.kind === "yakin" ? 6 : 9; c.d = rnd() < 0.5 ? -1 : 1; c.look = null; c.pos = null; this.lens(c.u, c.k === 0);
    }
    const s = c.t / c.end; let p, l;
    if (c.kind === "takip") { const q = c.u.r.position, y = c.u.w.yaw; c.y = c.look ? c.y + (((y - c.y + Math.PI) % (Math.PI * 2) + Math.PI * 2) % (Math.PI * 2) - Math.PI) * (1 - Math.exp(-dt * 1.3)) : y; const a = c.y + c.d * 0.42, D = nar ? 2.7 : 2.2; p = V3(q.x - Math.sin(a) * D, 1.62, q.z - Math.cos(a) * D); l = V3(q.x, 1.12, q.z); }
    else if (c.kind === "yakin") { const w = (x, y, z) => V3(x, y, z).applyMatrix4(M4(c.u.to.x, 0, c.u.to.z, 0, c.u.to.r)); p = w(c.d * (1.55 - s * 0.25), 1.42, nar ? -0.35 : -0.1); l = w(0, 1.05, 0.5); }
    else if (c.kind === "ofis") { p = V3(c.d * (5.6 - s * 2.2), 1.9, 6.6 - s * 0.7); l = V3(c.d * -0.6, 1.1, -0.5); }
    else { p = V3(-3.2 + s * 3.4, 3.7 - s * 0.7, 7.2 - s * 0.8); l = V3(0, 0.9, -1.6); }
    p.x = Math.max(-10.1, Math.min(10.1, p.x)); p.z = Math.max(-7.4, Math.min(7.6, p.z)); const f = 1 - Math.exp(-dt * 5); if (!c.look) { c.pos = p.clone(); c.look = l.clone(); } else { c.pos.lerp(p, f); c.look.lerp(l, f); }
    cam.position.copy(c.pos); cam.position.y += Math.sin(t * 0.9) * 0.006; cam.lookAt(c.look);
  }
  robot(u, t, dt) {
    if (u.w) return;
    const act = this.active === u.a.id, sel = this.sel === u.a.id, typing = act || (Math.sin(t * 0.31 + u.ph * 2.1) > -0.2 && u.status !== "off"), sp = act ? 15 : 9, k = this.reduced ? 0 : 1;
    const br = Math.sin(t * 1.5 + u.ph) * 0.004 * k; u.torso.rotation.x = (act ? -0.09 : -0.045) + br * 1.5; u.head.position.set(0, 0.61 + br, act ? -0.06 : -0.03);
    if (t > u.next) { u.next = t + 1.6 + Math.random() * 3.4; const r = Math.random(); u.goal = act ? V3(-0.12, 0.12 + Math.random() * 0.1, 0) : r < 0.45 ? V3(0, 0.22, 0) : r < 0.65 ? V3(-0.05, -0.65, 0) : r < 0.8 ? V3(-0.32, 0.1, 0) : V3(0.04, (Math.random() - 0.5) * 1.5, 0); }
    if (sel && !act && u.goal) u.goal.set(0.02, 0.75, 0);
    if (u.goal) u.look.lerp(u.goal, 1 - Math.exp(-dt * 5)); u.head.rotation.set(u.look.x + Math.sin(t * 0.9 + u.ph) * 0.012 * k, u.look.y, 0);
    const bl = (t + u.ph) % 4.3 < 0.11 ? 0.12 : 1; u.eyes.forEach((e) => (e.scale.y = bl));
    u.arms.forEach((A) => { const ph = A.sd > 0 ? 1.3 : 0; let x = A.sd * 0.085 - 0.06, y = 0.283, z = -0.34; if (typing) { x += Math.sin(t * sp * 0.37 + ph + u.ph) * 0.045 * k; y += Math.max(0, Math.sin(t * sp + ph)) * 0.013 * k; z += Math.sin(t * sp * 0.23 + ph) * 0.02 * k; } else if (A.sd > 0) { x = 0.29 + Math.sin(t * 1.1 + u.ph) * 0.012 * k; y = 0.29; z = -0.335 + Math.cos(t * 0.8 + u.ph) * 0.01 * k; } A.t.lerp(V3(x, y, z), A.init ? 1 - Math.exp(-dt * 12) : 1); A.init = 1; this.arm(A, A.t.x, A.t.y, A.t.z); });
  }
  frame(ms) {
    const dt = Math.min(0.05, this.last ? (ms - this.last) / 1000 : 0.016), raw = this.last ? ms - this.last : 16, rd = Math.min(0.25, raw / 1000); this.last = ms; this.clock += dt; const t = this.clock;
    let mv = false; this.units.forEach((u) => { if (u.from) { u.from.t += rd / u.from.d; const k = ease(Math.min(1, u.from.t)), a = u.from, b = u.to; let dr = ((b.r - a.r + Math.PI) % (Math.PI * 2) + Math.PI * 2) % (Math.PI * 2) - Math.PI; u.g.position.set(a.x + (b.x - a.x) * k, 0, a.z + (b.z - a.z) * k); u.g.rotation.y = a.r + dr * k; if (a.t >= 1) u.from = null; mv = true; } this.robot(u, t, dt); });
    if (mv || this.shadowT > 0) { this.r.shadowMap.needsUpdate = true; if (!mv) this.shadowT -= dt; }
    if (this.cam) { const c = this.cam; c.k = Math.min(1, c.k + rd / c.d); const k = ease(c.k); this.camera.position.lerpVectors(c.p0, c.p, k); this.ctl.target.lerpVectors(c.t0, c.t, k); if (c.k >= 1) this.cam = null; }
    this.units.forEach((u) => { const near = this.eye === u.a.id && this.camera.position.distanceTo(u.r.getWorldPosition(this.tmp || (this.tmp = V3(0, 0, 0)))) < 1.35; u.r.visible = u.chair.visible = !near; if (this.eye === u.a.id) this.labHost.style.opacity = near ? 0 : 1; });      // ajanın gözünden bakış: gövde ekranı kapatmasın
    if (!this.eye) this.labHost.style.opacity = 1;
    if (this.trk) { const u = this.trk, q = u.r.position; if (!u.w) { this.trk = null; if (this.sel === u.a.id) this.focus(u.a.id); } else { if (u.lp) { const dx = q.x - u.lp.x, dz = q.z - u.lp.z; for (const c of this.cam ? [this.cam.p, this.cam.p0, this.cam.t, this.cam.t0] : [this.camera.position, this.ctl.target]) { c.x += dx; c.z += dz; } } u.lp = q.clone(); } }
    this.expo(rd); if (this.cine) this.shoot(t, rd); else this.ctl.update(); const P = this.camera.position; P.x = Math.max(-10.2, Math.min(10.2, P.x)); P.y = Math.max(0.3, P.y); if (!this.cine) P.z = Math.max(String(this.sel).startsWith("b") || this.cam ? -12.9 : -7.4, P.z); const low = P.y < 3.3; this.lamps.forEach((l) => (l.visible = low));      // yukarıdan bakışta lambalar ekranı kesmesin
    this.walkers(t, dt);
    if (((t * 6) | 0) !== this.lt) { this.lt = (t * 6) | 0; this.rackLeds.forEach((l) => (l.visible = Math.random() > 0.22)); this.hooks.onTick?.(this.lt); }
    if (this.team && !this.reduced) this.nod(t);
    if (!this.cine) this.labels(); this.q > 0 ? this.comp.render(dt) : this.r.render(this.scene, this.camera);
    // yavaş cihazda kaliteyi kendisi düşürür
    if (!this.qLock) { this.ft.push(raw); if (this.ft.length >= 50) { const m = this.ft.sort((a, b) => a - b)[25]; this.ft = []; if (m > 42 && this.q > 0) { this.q--; this.bloom.enabled = this.q > 0; this.size(); this.hooks.onQuality?.(this.q); } } }
  }
  labels() {
    const v = V3(0, 0, 0), D = this.camera.position, put = [], vis = [];
    this.units.forEach((u) => { if (u.w) v.copy(u.r.position).setY(u.r.position.y + 1.02); else v.set(0, 1.62, 0.6).applyMatrix4(u.g.matrixWorld); const dist = v.distanceTo(D); v.project(this.camera); const on = v.z < 1 && Math.abs(v.x) < 1.05 && Math.abs(v.y) < 1.1 && dist > 2.1; u.lab.style.display = on ? "" : "none"; if (on) vis.push({ u, dist, x: ((v.x + 1) / 2) * this.w, y: ((1 - v.y) / 2) * this.h }); });
    this.team?.forEach((u) => { v.set(u.to.x, 2, u.to.z); const dist = v.distanceTo(D); v.project(this.camera); const on = v.z < 1 && Math.abs(v.x) < 1.05 && Math.abs(v.y) < 1.1 && dist > 5; u.lab.style.display = on ? "" : "none"; if (on) vis.push({ u, dist, x: ((v.x + 1) / 2) * this.w, y: ((1 - v.y) / 2) * this.h }); });
    vis.sort((a, b) => a.dist - b.dist).forEach((o) => {      // yakındaki yerinde kalır, arkadaki çakışırsa yukarı kayar
      const L = o.u.lab, key = L.className + "|" + L.textContent + "|" + (this.w | 0); if (L._k !== key || this.lt % 12 === 0 && L._t !== this.lt) { L._k = key; L._t = this.lt; L._w = L.offsetWidth; L._h = L.offsetHeight; } const w = L._w + 4, h = L._h + 3,      // ölçü her karede değil, yazı değişince alınır
        x = Math.max(w / 2, Math.min(this.w - w / 2, o.x)); let y = o.y, n = 0, c; while (n++ < 12 && (c = put.find((q) => Math.abs(q.x - x) < (q.w + w) / 2 && y > q.y - q.h && y - h < q.y))) y = c.y - c.h;
      if (o.u.back && (n > 2 || y - h < 0)) { o.u.lab.style.visibility = "hidden"; return; } o.u.lab.style.visibility = "";      // yer yoksa ekip etiketi ajanların üstüne binmez
      put.push({ x, y, w, h }); const k = o.u.ly == null ? 1 : 0.3; o.u.ly = o.u.ly == null ? y : o.u.ly + (y - o.u.ly) * k; o.u.lab.style.transform = `translate(-50%,-100%) translate(${x.toFixed(1)}px,${o.u.ly.toFixed(1)}px)`; o.u.lab.style.zIndex = 100 - Math.round(o.dist * 3) + (this.active === o.u.a.id ? 100 : 0);
    });
  }
  clocks() { const x = this.clkCv.getContext("2d"), w = 1024, h = 200; x.fillStyle = "#0f0f0b"; x.fillRect(0, 0, w, h); [["NEW YORK", "America/New_York"], ["İSTANBUL", "Europe/Istanbul"], ["LONDRA", "Europe/London"], ["TOKYO", "Asia/Tokyo"]].forEach(([n, z], i) => { const X = i * 256 + 128; x.textAlign = "center"; x.fillStyle = "#9f9a8b"; x.font = "600 26px system-ui,sans-serif"; x.fillText(n, X, 62); x.fillStyle = "#f4f2eb"; x.font = "700 68px ui-monospace,Menlo,monospace"; x.fillText(new Date().toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit", timeZone: z }), X, 140); }); this.clks.forEach((t) => (t.needsUpdate = true)); }
}
