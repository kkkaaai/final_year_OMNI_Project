/**
 * OMNI-FT — Memory Network Graph
 * Force-directed graph drawn on canvas. Section nodes link to a center node,
 * memory items link to their section.
 * Depends on: shared.js (API, get, renderStatus)
 */

const canvas = document.getElementById('memory-canvas');
const ctx = canvas.getContext('2d');
const tooltip = document.getElementById('tooltip');
const emptyMsg = document.getElementById('empty-msg');

const SECTION_COLORS = {
  'About the User': '#6366F1',
  'Preferences':    '#F59E0B',
  'Work':           '#10B981',
  'Apps & Shortcuts': '#3B82F6',
  'Relationships':  '#EC4899',
};

let nodes = [];
let edges = [];
let dragging = null;
let hovered = null;
let mouse = { x: 0, y: 0 };
let dpr = 1;

/* ---- Init ---- */

(async function init() {
  // Status
  const health = await get('/health');
  renderStatus(health);

  // Memory data
  const data = await get('/memory/');
  if (!data || !data.memory_content) { emptyMsg.style.display = 'block'; return; }

  const sections = parseMemory(data.memory_content);
  const hasItems = Object.values(sections).some(a => a.length > 0);
  if (!hasItems) { emptyMsg.style.display = 'block'; return; }

  buildGraph(sections);
  resize();
  window.addEventListener('resize', resize);
  canvas.addEventListener('mousemove', onMouseMove);
  canvas.addEventListener('mousedown', onMouseDown);
  canvas.addEventListener('mouseup', onMouseUp);
  canvas.addEventListener('mouseleave', onMouseLeave);
  requestAnimationFrame(tick);
})();

/* ---- Build Graph ---- */

function buildGraph(sections) {
  nodes = [];
  edges = [];

  const cx = canvas.clientWidth / 2;
  const cy = canvas.clientHeight / 2;

  // Center node
  const center = {
    id: '__center__',
    label: 'OMNI',
    x: cx,
    y: cy,
    vx: 0, vy: 0,
    radius: 28,
    type: 'center',
    color: '#1e1e1e',
    fixed: false,
  };
  nodes.push(center);

  const sectionNames = Object.keys(sections);
  const angleStep = (2 * Math.PI) / Math.max(sectionNames.length, 1);

  sectionNames.forEach((name, si) => {
    const items = sections[name];
    const angle = angleStep * si - Math.PI / 2;
    const dist = 160 + items.length * 18;

    const sNode = {
      id: `section_${si}`,
      label: name,
      x: cx + Math.cos(angle) * dist + (Math.random() - 0.5) * 40,
      y: cy + Math.sin(angle) * dist + (Math.random() - 0.5) * 40,
      vx: 0, vy: 0,
      radius: 18,
      type: 'section',
      color: SECTION_COLORS[name] || '#86868b',
      fixed: false,
    };
    nodes.push(sNode);
    edges.push({ source: center, target: sNode, strength: 0.003 });

    const iAngleStep = items.length > 1 ? (Math.PI * 0.8) / (items.length - 1) : 0;
    const iAngleStart = angle - (Math.PI * 0.4);

    items.forEach((item, ii) => {
      const iAngle = items.length > 1 ? iAngleStart + iAngleStep * ii : angle;
      const iDist = 70 + Math.random() * 30;

      const iNode = {
        id: `item_${si}_${ii}`,
        label: item,
        x: sNode.x + Math.cos(iAngle) * iDist + (Math.random() - 0.5) * 20,
        y: sNode.y + Math.sin(iAngle) * iDist + (Math.random() - 0.5) * 20,
        vx: 0, vy: 0,
        radius: 8,
        type: 'item',
        color: SECTION_COLORS[name] || '#86868b',
        fixed: false,
      };
      nodes.push(iNode);
      edges.push({ source: sNode, target: iNode, strength: 0.008 });
    });
  });
}

/* ---- Physics ---- */

function simulate() {
  const damping = 0.92;
  const repulsion = 800;
  const centerGravity = 0.0004;
  const cx = canvas.clientWidth / 2;
  const cy = canvas.clientHeight / 2;

  // Repulsion between all nodes
  for (let i = 0; i < nodes.length; i++) {
    for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j];
      let dx = b.x - a.x, dy = b.y - a.y;
      let dist = Math.sqrt(dx * dx + dy * dy) || 1;
      let minDist = a.radius + b.radius + 30;
      let force = repulsion / (dist * dist);

      // Extra repulsion when overlapping
      if (dist < minDist) force += (minDist - dist) * 0.05;

      const fx = (dx / dist) * force;
      const fy = (dy / dist) * force;
      if (!a.dragged) { a.vx -= fx; a.vy -= fy; }
      if (!b.dragged) { b.vx += fx; b.vy += fy; }
    }
  }

  // Edge attraction
  for (const e of edges) {
    const a = e.source, b = e.target;
    let dx = b.x - a.x, dy = b.y - a.y;
    let dist = Math.sqrt(dx * dx + dy * dy) || 1;
    let targetDist = a.type === 'center' ? 200 : 90;
    let force = (dist - targetDist) * e.strength;
    const fx = (dx / dist) * force;
    const fy = (dy / dist) * force;
    if (!a.dragged) { a.vx += fx; a.vy += fy; }
    if (!b.dragged) { b.vx -= fx; b.vy -= fy; }
  }

  // Gravity toward center
  for (const n of nodes) {
    if (n.dragged) continue;
    n.vx += (cx - n.x) * centerGravity;
    n.vy += (cy - n.y) * centerGravity;
    n.vx *= damping;
    n.vy *= damping;
    n.x += n.vx;
    n.y += n.vy;
  }
}

/* ---- Render ---- */

function draw() {
  const w = canvas.width / dpr;
  const h = canvas.height / dpr;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.save();
  ctx.scale(dpr, dpr);

  // Edges
  for (const e of edges) {
    ctx.beginPath();
    ctx.moveTo(e.source.x, e.source.y);
    ctx.lineTo(e.target.x, e.target.y);
    ctx.strokeStyle = 'rgba(0,0,0,0.06)';
    ctx.lineWidth = 1;
    ctx.stroke();
  }

  // Nodes
  for (const n of nodes) {
    ctx.beginPath();
    ctx.arc(n.x, n.y, n.radius, 0, Math.PI * 2);

    if (n.type === 'center') {
      ctx.fillStyle = '#1e1e1e';
      ctx.fill();
      ctx.font = '600 12px Inter, -apple-system, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillStyle = '#fff';
      ctx.fillText(n.label, n.x, n.y);
    } else if (n.type === 'section') {
      ctx.fillStyle = n.color;
      ctx.fill();
      // Label below
      ctx.font = '600 11px Inter, -apple-system, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      ctx.fillStyle = '#1e1e1e';
      ctx.fillText(n.label, n.x, n.y + n.radius + 6);
    } else {
      // Item node
      const isHovered = hovered === n;
      ctx.fillStyle = isHovered ? n.color : hexAlpha(n.color, 0.15);
      ctx.fill();
      if (!isHovered) {
        ctx.strokeStyle = hexAlpha(n.color, 0.3);
        ctx.lineWidth = 1;
        ctx.stroke();
      }
    }
  }

  ctx.restore();
}

function hexAlpha(hex, alpha) {
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  return `rgba(${r},${g},${b},${alpha})`;
}

/* ---- Loop ---- */

function tick() {
  simulate();
  draw();
  requestAnimationFrame(tick);
}

/* ---- Interaction ---- */

function resize() {
  dpr = window.devicePixelRatio || 1;
  const rect = canvas.parentElement.getBoundingClientRect();
  canvas.width = rect.width * dpr;
  canvas.height = rect.height * dpr;
  canvas.style.width = rect.width + 'px';
  canvas.style.height = rect.height + 'px';
}

function getNodeAt(x, y) {
  for (let i = nodes.length - 1; i >= 0; i--) {
    const n = nodes[i];
    const dx = x - n.x, dy = y - n.y;
    if (dx * dx + dy * dy < (n.radius + 4) * (n.radius + 4)) return n;
  }
  return null;
}

function canvasCoords(e) {
  const r = canvas.getBoundingClientRect();
  return { x: e.clientX - r.left, y: e.clientY - r.top };
}

function onMouseMove(e) {
  const p = canvasCoords(e);
  mouse = p;

  if (dragging) {
    dragging.x = p.x;
    dragging.y = p.y;
    dragging.vx = 0;
    dragging.vy = 0;
    return;
  }

  const n = getNodeAt(p.x, p.y);
  hovered = n;
  canvas.style.cursor = n ? 'grab' : 'default';

  if (n && n.type === 'item') {
    tooltip.textContent = n.label;
    tooltip.className = 'memory-tooltip visible';
    tooltip.style.left = (p.x + 14) + 'px';
    tooltip.style.top = (p.y - 10) + 'px';
  } else {
    tooltip.className = 'memory-tooltip';
  }
}

function onMouseDown(e) {
  const p = canvasCoords(e);
  const n = getNodeAt(p.x, p.y);
  if (n) {
    dragging = n;
    n.dragged = true;
    canvas.style.cursor = 'grabbing';
  }
}

function onMouseUp() {
  if (dragging) {
    dragging.dragged = false;
    dragging = null;
    canvas.style.cursor = hovered ? 'grab' : 'default';
  }
}

function onMouseLeave() {
  if (dragging) { dragging.dragged = false; dragging = null; }
  hovered = null;
  tooltip.className = 'memory-tooltip';
}
