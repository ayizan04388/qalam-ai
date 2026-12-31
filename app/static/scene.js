// 3D copy aur qalam. Qalam sach mein panne par likhti hai: strokes ek canvas par bante hain
// aur wahi canvas panne ki texture hai.
import * as THREE from "./three.min.js";

const PAGE_W = 3.3, PAGE_H = 4.2;
const TEX_W = 880, TEX_H = 1120;
const LINE = 70, TOP = 150, MARGIN = 150;
const BLUE = "#1b2f9b", RED = "#d9202f";
const NIB = (-42 * Math.PI) / 180; // kati hui qalam ka kona: isi se patli-moti lakeer banti hai

const WORDMARK = [ // "qalam", haath se banaye gaye strokes
  "M62 40 C28 26 6 52 8 78 C10 104 46 104 60 74 L64 40 L58 132 C58 146 70 142 78 132",
  "M146 46 C120 32 94 54 94 78 C94 104 124 104 142 76 L148 44 L144 88 C143 101 153 102 163 92",
  "M186 -6 L177 84 C176 101 186 102 197 92",
  "M264 46 C238 32 212 54 212 78 C212 104 242 104 260 76 L266 44 L262 88 C261 101 271 102 281 92",
  "M300 44 L295 100 M298 72 C308 46 328 40 326 62 L322 100 M325 72 C334 46 356 40 354 62 L350 88 C349 101 359 102 370 92",
];

const rand = (a, b) => a + Math.random() * (b - a);
const ease = (t) => (t < 0.5 ? 2 * t * t : 1 - (2 - 2 * t) ** 2 / 2);

function samplePaths(paths, x, y, scale) {
  const strokes = [];
  for (const d of paths.flatMap((p) => p.split(/(?=M)/))) {
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", d);
    const length = path.getTotalLength(), pts = [];
    for (let s = 0; s <= length; s += 1.5) {
      const p = path.getPointAtLength(s);
      pts.push([x + p.x * scale, y + p.y * scale]);
    }
    strokes.push(pts);
  }
  return strokes;
}

function word(x, base, width, devanagari) {
  const pts = [], loops = Math.max(2, Math.round(width / 21)), step = width / loops;
  const tall = Math.floor(rand(0, loops));
  for (let i = 0; i < loops; i++) {
    const h = i === tall ? 42 : rand(17, 25), lean = rand(5, 9);
    for (let t = 0; t < 1; t += 0.05) {
      const a = t * Math.PI * 2;
      pts.push([x + (i + t) * step + Math.sin(a) * lean, base - (h * (1 - Math.cos(a))) / 2]);
    }
  }
  const strokes = [pts];
  if (devanagari) strokes.push([[x - 4, base - 31], [x + width / 2, base - 32], [x + width + 6, base - 31]]);
  return strokes;
}

function writtenLine(row, until, devanagari) {
  const base = TOP + row * LINE - 8, strokes = [];
  let x = MARGIN + 26;
  while (x < until - 60) {
    const w = Math.min(rand(55, 135), until - x);
    strokes.push(...word(x, base, w, devanagari));
    x += w + 30;
  }
  return strokes;
}

function blankPage() {
  const canvas = document.createElement("canvas");
  canvas.width = TEX_W;
  canvas.height = TEX_H;
  const c = canvas.getContext("2d");
  c.fillStyle = "#f8faff";
  c.fillRect(0, 0, TEX_W, TEX_H);
  c.fillStyle = "#a9bdec";
  for (let y = TOP; y < TEX_H - 20; y += LINE) c.fillRect(0, y, TEX_W, 2);
  c.fillStyle = "#ee8e96";
  c.fillRect(MARGIN, 0, 2, TEX_H);
  c.fillRect(MARGIN - 8, 0, 2, TEX_H);
  return canvas;
}

// panna halka sa muda hua hai; qalam ki nok ko bhi yahi unchai chahiye
const bend = (x, y) => 0.09 * (x / PAGE_W + 0.1) ** 2 * 4 + 0.05 * Math.sin((y / PAGE_H) * 2.4);

function pageGeometry() {
  const g = new THREE.PlaneGeometry(PAGE_W, PAGE_H, 24, 24), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) p.setZ(i, bend(p.getX(i), p.getY(i)));
  g.computeVertexNormals();
  return g;
}

function buildPen() {
  const pen = new THREE.Group(), tilt = new THREE.Group();
  pen.add(tilt);
  const reed = new THREE.MeshStandardMaterial({ color: "#d99a2b", roughness: 0.42 });
  const node = new THREE.MeshStandardMaterial({ color: "#9a5f17", roughness: 0.6 });
  const thread = new THREE.MeshStandardMaterial({ color: "#d9202f", roughness: 0.7 });
  const ink = new THREE.MeshStandardMaterial({ color: BLUE, roughness: 0.25 });
  const cut = new THREE.MeshStandardMaterial({ color: "#f0cf8e", roughness: 0.7 });
  const add = (geometry, material, y) => {
    const m = new THREE.Mesh(geometry, material);
    m.position.y = y;
    m.castShadow = true;
    tilt.add(m);
    return m;
  };
  // y = 0 nok hai
  const nib = add(new THREE.CylinderGeometry(0.06, 0.03, 0.2, 20), ink, 0.1);
  nib.scale.z = 0.35;
  const neck = add(new THREE.CylinderGeometry(0.1, 0.06, 0.34, 20), cut, 0.36);
  neck.scale.z = 0.62;
  const outline = [[0.085, 0.5], [0.105, 0.62], [0.105, 1.45], [0.118, 1.5], [0.105, 1.55], [0.11, 2.45], [0.124, 2.5], [0.11, 2.55], [0.108, 3.05], [0.08, 3.1], [0, 3.1]];
  add(new THREE.LatheGeometry(outline.map(([r, y]) => new THREE.Vector2(r, y)), 28), reed, 0);
  for (const y of [1.5, 2.5]) add(new THREE.CylinderGeometry(0.121, 0.121, 0.035, 28), node, y);
  for (let i = 0; i < 5; i++) {
    const ring = add(new THREE.TorusGeometry(0.108, 0.017, 8, 28), thread, 0.72 + i * 0.032);
    ring.rotation.x = Math.PI / 2;
  }
  tilt.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(0.55, 0.42, 0.72).normalize());
  return { pen, tilt, ink, thread };
}

export function createScene(canvas, { still = false } = {}) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 50);

  scene.add(new THREE.HemisphereLight("#ffffff", "#8fa3ee", 1.55));
  const sun = new THREE.DirectionalLight("#fff6e2", 1.75);
  sun.position.set(-3.2, 4.5, 6);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, { left: -4, right: 4, top: 4, bottom: -4 });
  sun.shadow.radius = 5;
  sun.shadow.bias = -0.0006;
  scene.add(sun);

  const world = new THREE.Group();
  scene.add(world);
  const geometry = pageGeometry();
  const { pen, ink } = buildPen();

  let page, ctx, texture;
  const old = []; // likhe ja chuke panne, peeche jama hote hain
  const queue = [];
  let stroke = null, at = 0, travel = null, row = 0;
  let stage = "idle", hindi = false, rest = 0, clock = 0;
  const nibAt = [MARGIN + 60, TOP + 40];
  let lift = 0.5;
  const pointer = { x: 0, y: 0 }, turn = { x: 0, y: 0 };

  function newPage() {
    if (page) {
      page.userData = { t: 0, spin: rand(-0.16, 0.16), dx: rand(-0.35, 0.35) };
      old.unshift(page);
      if (old.length > 4) {
        const gone = old.pop();
        world.remove(gone);
        gone.material.map.dispose();
        gone.material.dispose();
      }
    }
    const paper = blankPage();
    ctx = paper.getContext("2d");
    texture = new THREE.CanvasTexture(paper);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = 4;
    page = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ map: texture, roughness: 0.9, side: THREE.DoubleSide }));
    page.receiveShadow = page.castShadow = true;
    world.add(page);
    page.add(pen);
    page.userData.enter = old.length ? 0 : 1;
    row = 0;
    queue.length = 0;
    stroke = travel = null;
  }

  const put = (strokes, color = BLUE, width = 7) => strokes.forEach((pts) => queue.push({ pts, color, width }));

  function fill() {
    // qalam ke paas likhne ko kuch na bache to stage ke hisaab se naya kaam
    const last = Math.floor((TEX_H - TOP) / LINE) - 1;
    if (stage === "plan") {
      if (row > 8) return newPage();
      row += row ? 2 : 1;
      put([[[MARGIN - 60, TOP + row * LINE - 26], [MARGIN - 46, TOP + row * LINE - 12], [MARGIN - 28, TOP + row * LINE - 42]]], BLUE, 6);
      put(writtenLine(row, rand(480, 760), hindi));
    } else if (stage === "write") {
      if (row >= last) return newPage();
      row += 1;
      put(writtenLine(row, row % 4 === 0 ? rand(420, 620) : 820, hindi));
    } else if (stage === "review") {
      const y = TOP + Math.ceil(rand(1, 11)) * LINE - 4, x = rand(200, 420), w = rand(150, 320);
      const kind = Math.random();
      if (kind < 0.45) put([[[x, y], [x + w / 2, y + 5], [x + w, y - 2]]], RED, 6);
      else if (kind < 0.75) {
        const ring = [];
        for (let a = 0; a < 6.7; a += 0.12) ring.push([x + w / 2 + Math.cos(a - 2) * (w / 2 + a), y - 20 + Math.sin(a - 2) * (30 + a)]);
        put([ring], RED, 6);
      } else put([[[52, y - 34], [70, y - 6], [112, y - 58]]], RED, 8);
      rest = 0.35;
    } else if (stage === "idle" && row === 0) {
      row = 1;
      put(samplePaths(WORDMARK, 222, TOP + LINE * 4 - 210, 1.52), BLUE, 21);
      put(samplePaths(["M0 10 C120 -14 260 26 360 -4"], 232, TOP + LINE * 4 + 52, 1.5), RED, 11);
    }
  }

  function segment([x0, y0], [x1, y1], { color, width }) {
    const dx = (Math.cos(NIB) * width) / 2, dy = (Math.sin(NIB) * width) / 2;
    ctx.fillStyle = ctx.strokeStyle = color;
    ctx.lineWidth = 1.6;
    ctx.lineJoin = "round";
    ctx.beginPath();
    ctx.moveTo(x0 - dx, y0 - dy);
    ctx.lineTo(x0 + dx, y0 + dy);
    ctx.lineTo(x1 + dx, y1 + dy);
    ctx.lineTo(x1 - dx, y1 - dy);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  }

  function write(dt) {
    if (rest > 0) return void (rest -= dt);
    if (!stroke) {
      if (!queue.length) fill();
      if (!queue.length) return;
      stroke = queue.shift();
      at = 0;
      const [x, y] = stroke.pts[0], far = Math.hypot(x - nibAt[0], y - nibAt[1]);
      travel = { from: [...nibAt], t: 0, time: 0.09 + far / 2600 };
      ink.color.set(stroke.color);
    }
    if (travel) {
      travel.t += dt / travel.time;
      const k = ease(Math.min(1, travel.t)), [x, y] = stroke.pts[0];
      nibAt[0] = travel.from[0] + (x - travel.from[0]) * k;
      nibAt[1] = travel.from[1] + (y - travel.from[1]) * k;
      lift = Math.sin(Math.PI * k) * Math.min(0.3, travel.time * 0.5);
      if (travel.t >= 1) travel = null;
      return;
    }
    lift = 0;
    let left = dt * (stage === "idle" ? 560 : 1050);
    while (left > 0 && at < stroke.pts.length - 1) {
      const next = stroke.pts[at + 1];
      const gap = Math.hypot(next[0] - nibAt[0], next[1] - nibAt[1]);
      const k = Math.min(1, left / (gap || 1));
      const to = [nibAt[0] + (next[0] - nibAt[0]) * k, nibAt[1] + (next[1] - nibAt[1]) * k];
      segment(nibAt, to, stroke);
      nibAt[0] = to[0];
      nibAt[1] = to[1];
      left -= gap;
      if (k === 1) at++;
    }
    texture.needsUpdate = true;
    if (at >= stroke.pts.length - 1) stroke = null;
  }

  function place(dt) {
    const x = (nibAt[0] / TEX_W - 0.5) * PAGE_W, y = (0.5 - nibAt[1] / TEX_H) * PAGE_H;
    const idle = !stroke && !queue.length;
    const hover = idle ? 0.32 + Math.sin(clock * 1.6) * 0.05 : lift;
    pen.position.z += (bend(x, y) + 0.012 + hover - pen.position.z) * Math.min(1, dt * 22);
    pen.position.x = x;
    pen.position.y = y;
    pen.rotation.z = Math.sin(clock * 7) * (idle ? 0.01 : 0.035);

    if (page.userData.enter < 1) {
      page.userData.enter = Math.min(1, page.userData.enter + dt * 1.7);
      const k = 1 - ease(page.userData.enter);
      page.position.set(k * 0.6, -k * 3.6, k * 0.9);
      page.rotation.z = -k * 0.25;
    }
    old.forEach((sheet, i) => {
      const s = sheet.userData;
      s.t = Math.min(1, s.t + dt * 1.5);
      const k = ease(s.t);
      sheet.position.x += (s.dx * k - sheet.position.x) * Math.min(1, dt * 5);
      sheet.position.y = Math.sin(Math.PI * k) * 0.35 + 0.1 * k * (i + 1);
      sheet.position.z = -0.16 * (i + 1) * k;
      sheet.rotation.z = s.spin * k;
      sheet.material.color.setScalar(1 - 0.17 * k - 0.05 * i); // purane panne halke gehre, taaki alag dikhein
    });

    turn.x += (pointer.y * 0.09 - turn.x) * Math.min(1, dt * 3);
    turn.y += (pointer.x * 0.16 - turn.y) * Math.min(1, dt * 3);
    world.rotation.set(-0.5 + turn.x + Math.sin(clock * 0.5) * 0.015, -0.3 + turn.y, 0.13);
  }

  function resize() {
    const { clientWidth: w, clientHeight: h } = canvas;
    if (!w || !h) return;
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // panna aur poori qalam hamesha andar rahe
    camera.position.set(0, 0, Math.max(10.4, 9 / camera.aspect));
    camera.updateProjectionMatrix();
    if (still) renderer.render(scene, camera);
  }

  let last = 0, visible = true;
  function frame(now) {
    if (!visible) return;
    const dt = Math.min(0.05, (now - last) / 1000 || 0);
    last = now;
    clock += dt;
    write(dt);
    place(dt);
    renderer.render(scene, camera);
    requestAnimationFrame(frame);
  }

  function finishNow() {
    // jinhe hilna-dulna pasand nahi unke liye seedha likha hua panna
    for (let i = 0; i < 4000 && (i < 2 || stroke || queue.length); i++) write(0.05);
    page.userData.enter = 1;
    page.position.set(0, 0, 0);
    page.rotation.z = 0;
    for (let i = 0; i < 30; i++) place(0.05);
    renderer.render(scene, camera);
  }

  newPage();
  resize();
  new ResizeObserver(resize).observe(canvas);
  if (still) finishNow();
  else {
    addEventListener("pointermove", (e) => {
      pointer.x = (e.clientX / innerWidth) * 2 - 1;
      pointer.y = (e.clientY / innerHeight) * 2 - 1;
    }, { passive: true });
    new IntersectionObserver(([entry]) => {
      const before = visible;
      visible = entry.isIntersecting;
      if (visible && !before) { last = performance.now(); requestAnimationFrame(frame); }
    }).observe(canvas);
    requestAnimationFrame(frame);
  }

  return {
    setStage(name, { devanagari = hindi } = {}) {
      hindi = devanagari;
      if (still || name === stage) return;
      stage = name;
      queue.length = 0;
      rest = 0;
      if (name === "plan" || name === "write" || name === "idle") newPage();
      if (name === "done") {
        ink.color.set(RED);
        put([[[560, 930], [622, 1000], [650, 990], [806, 800]]], RED, 22);
      }
    },
  };
}
