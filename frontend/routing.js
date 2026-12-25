
'use strict';

const vietnam = [[8.3, 102.1], [23.5, 109.6]];
const map = L.map('map', {minZoom: 4});
map.fitBounds(vietnam);
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);
L.control.scale({imperial: false}).addTo(map);

const form = document.getElementById('routing-form');
const fields = form.elements;
const status = document.getElementById('route-status');
const apiUrl = document.getElementById('api-url');
const token = document.getElementById('api-token');
const connection = document.getElementById('connection');
const apiStatus = document.getElementById('api-status');
const resultPanel = document.getElementById('route-result');
const showNodes = document.getElementById('show-nodes');
const animate = document.getElementById('route-animate');
const submit = form.querySelector('[type="submit"]');
const pickButtons = [...form.querySelectorAll('[data-pick]')];
const endpointLayer = L.layerGroup().addTo(map);
const routeLayer = L.layerGroup().addTo(map);
const nodeLayer = L.layerGroup().addTo(map);
const stepLayer = L.layerGroup().addTo(map);
const stepList = document.getElementById('route-steps');
const routeEta = document.getElementById('route-eta');
const number = new Intl.NumberFormat('vi-VN', {maximumFractionDigits: 3});
const colors = {source: '#00785f', target: '#bb360e'};
let picking = null;
let points = [];
let current;
let frame;
let vehicle;
let selectedStep;

apiUrl.value = localStorage.getItem('pathfinding-api-url') || '';
connection.open = !apiUrl.value;

function apiBase() {
  if (!apiUrl.value.trim()) throw new Error('Nhập API URL trong phần Kết nối API.');
  const url = new URL(apiUrl.value.trim());
  const local = ['localhost', '127.0.0.1'].includes(url.hostname);
  if (url.username || url.password || url.search || url.hash ||
      (url.protocol !== 'https:' && !(local && url.protocol === 'http:'))) {
    throw new Error('Dùng URL HTTPS hoặc HTTP trên localhost.');
  }
  const base = url.href.replace(/\/+$/, '');
  localStorage.setItem('pathfinding-api-url', base);
  return base;
}

function setPicking(field) {
  picking = field;
  pickButtons.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.pick === field)));
  map.getContainer().style.cursor = field ? 'crosshair' : '';
}

function readPoint(field) {
  const parts = fields[field].value.split(',').map(value => value.trim());
  if (parts.length !== 2 || parts.some(value => !value)) return null;
  const [lat, lon] = parts.map(Number);
  return Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180
    ? [lat, lon] : null;
}

function drawEndpoints() {
  endpointLayer.clearLayers();
  for (const field of ['source', 'target']) {
    const point = readPoint(field);
    if (!point) continue;
    L.circleMarker(point, {radius: 8, color: 'white', weight: 2, fillColor: colors[field], fillOpacity: 1})
      .bindTooltip(field === 'source' ? 'Điểm đi' : 'Điểm đến').addTo(endpointLayer);
  }
  document.getElementById('map-legend').hidden = !readPoint('source') && !readPoint('target');
}

function stopAnimation() {
  cancelAnimationFrame(frame);
  frame = undefined;
  animate.textContent = 'Chạy xe';
}

function clearRoute() {
  stopAnimation();
  routeLayer.clearLayers();
  nodeLayer.clearLayers();
  stepLayer.clearLayers();
  stepList.replaceChildren();
  selectedStep = undefined;
  vehicle = undefined;
  points = [];
  resultPanel.hidden = true;
  animate.disabled = true;
}

function selectOnMap({latlng}) {
  const field = picking || (!readPoint('source') ? 'source' : !readPoint('target') ? 'target' : null);
  if (!field) return;
  current?.abort();
  clearRoute();
  fields[field].value = latlng.lat.toFixed(6) + ', ' + latlng.lng.toFixed(6);
  setPicking(null);
  drawEndpoints();
  status.textContent = field === 'source' ? 'Đã đặt điểm đi.' : 'Đã đặt điểm đến.';
}
map.on('click', selectOnMap);
document.getElementById('reset-view').addEventListener('click', () => map.fitBounds(vietnam));

for (const button of pickButtons) {
  button.addEventListener('click', () => {
    setPicking(picking === button.dataset.pick ? null : button.dataset.pick);
    status.textContent = picking ? 'Bấm vào bản đồ để chọn vị trí.' : 'Đã hủy chọn điểm.';
  });
}
for (const field of ['source', 'target']) {
  fields[field].addEventListener('input', () => {
    current?.abort();
    clearRoute();
    drawEndpoints();
    status.textContent = 'Bấm Tìm đường để tính tuyến mới.';
  });
}

document.getElementById('check-api').addEventListener('click', async () => {
  apiStatus.textContent = 'Đang kết nối…';
  try {
    const response = await fetch(apiBase() + '/health', {signal: AbortSignal.timeout(10000)});
    const info = await response.json();
    if (!response.ok || info.profile !== 'car-distance-v1' || info.backend !== 'cuda') {
      throw new Error('Hãy khởi động phiên bản API OpenStreetMap trong notebook mới.');
    }
    apiStatus.textContent = 'CUDA sẵn sàng · ' + number.format(info.vertices) + ' nút · ' + number.format(info.edges) + ' cạnh' +
      (info.directions_schema ? '' : ' · Cần notebook mới để có chỉ đường.');
  } catch (error) {
    apiStatus.textContent = 'Lỗi: ' + error.message;
  }
});

function drawNodes() {
  nodeLayer.clearLayers();
  if (!showNodes.checked) return;
  const stride = Math.max(1, Math.ceil(points.length / 300));
  for (let i = 0; i < points.length; i += stride) {
    L.circleMarker(points[i], {radius: 3, color: '#1258c5', fillColor: 'white',
      fillOpacity: 1, weight: 1, interactive: false}).addTo(nodeLayer);
  }
}

const maneuvers = {
  depart: ['↑', 'Bắt đầu theo'],
  continue: ['↑', 'Tiếp tục theo'],
  left: ['↰', 'Rẽ trái vào'],
  right: ['↱', 'Rẽ phải vào'],
  uturn: ['↶', 'Quay đầu vào'],
  roundabout: ['⟳', 'Đi qua vòng xuyến'],
  exit_roundabout: ['↗', 'Ra khỏi vòng xuyến vào'],
};

function formatDuration(seconds) {
  if (seconds === 0) return '0 phút';
  if (seconds < 60) return 'dưới 1 phút';
  const minutes = Math.round(seconds / 60);
  const hours = Math.floor(minutes / 60);
  return hours ? hours + ' giờ ' + minutes % 60 + ' phút' : minutes + ' phút';
}

function addDirections(data) {
  const note = document.getElementById('directions-note');
  const count = document.getElementById('step-count');
  const steps = data.steps;
  routeEta.textContent = Number.isFinite(data.duration_s)
    ? 'Thời gian lái xe ước tính · ' + formatDuration(data.duration_s) : '';
  count.textContent = steps?.length ? '· ' + number.format(steps.length) + ' chặng' : '';
  note.hidden = Boolean(steps?.length);
  note.textContent = steps ? 'Hai điểm ghép vào cùng một nút đường.' : 'Dùng notebook mới để xem tên đường và hướng rẽ.';
  if (!steps?.length) return;
  const items = document.createDocumentFragment();
  for (const step of steps) {
    const [icon, action] = maneuvers[step.maneuver] || maneuvers.continue;
    const row = document.createElement('li');
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'direction-step';
    button.setAttribute('aria-pressed', 'false');
    const glyph = document.createElement('span');
    glyph.className = 'step-icon';
    glyph.setAttribute('aria-hidden', 'true');
    glyph.textContent = icon;
    const description = document.createElement('span');
    description.textContent = action;
    if (step.road || step.maneuver !== 'roundabout') {
      const name = document.createElement('span');
      name.className = 'step-road';
      name.textContent = step.road || 'Đường chưa có tên';
      description.append(name);
    }
    const distance = document.createElement('span');
    distance.className = 'step-distance';
    distance.textContent = step.distance_m < 1000 ? number.format(step.distance_m) + ' m'
      : number.format(step.distance_m / 1000) + ' km';
    button.append(glyph, description, distance);
    button.addEventListener('click', () => {
      const wasSelected = selectedStep === button;
      selectedStep?.setAttribute('aria-pressed', 'false');
      stepLayer.clearLayers();
      selectedStep = undefined;
      if (wasSelected) return;
      const section = points.slice(step.start_index, step.end_index + 1);
      const line = L.polyline(section, {color: '#a73a0c', weight: 8, interactive: false}).addTo(stepLayer);
      map.fitBounds(line.getBounds(), {padding: [35, 35], maxZoom: 17});
      selectedStep = button;
      button.setAttribute('aria-pressed', 'true');
    });
    row.append(button);
    items.append(row);
  }
  stepList.append(items);
}

function renderRoute(data, source, target, elapsed) {
  points = data.geometry;
  L.polyline(points, {color: '#fff', weight: 9, interactive: false}).addTo(routeLayer);
  const line = L.polyline(points, {color: '#1258c5', weight: 5, interactive: false}).addTo(routeLayer);
  [source, target].forEach((point, i) => {
    if (data.snap_m[i] >= 5) {
      L.polyline([point, data.snapped[i]], {dashArray: '4 6', color: '#475963', weight: 2,
        interactive: false}).addTo(routeLayer);
      L.circleMarker(data.snapped[i], {radius: 4, color: '#1258c5', weight: 2,
        fillColor: '#fff', fillOpacity: 1, interactive: false}).addTo(routeLayer);
    }
  });
  drawNodes();
  map.fitBounds(line.getBounds().extend(source).extend(target), {padding: [30, 30], maxZoom: 17});
  document.getElementById('route-distance').textContent = number.format(data.cost / 1000) + ' km';
  document.getElementById('route-edges').textContent = number.format(points.length - 1) + ' đoạn';
  document.getElementById('cpu-time').textContent = number.format(data.cpu_ms) + ' ms';
  document.getElementById('gpu-time').textContent = number.format(data.gpu_ms) + ' ms';
  document.getElementById('speedup').textContent = data.speedup == null ? '—' : number.format(data.speedup) + '×';
  if (data.gpu_e2e_ms != null) {
    document.getElementById('cpu-time').title = 'CPU compute; end-to-end: ' + number.format(data.cpu_e2e_ms) + ' ms';
    document.getElementById('gpu-time').title = 'GPU compute; end-to-end: ' + number.format(data.gpu_e2e_ms) + ' ms';
    console.table({compute_cpu_ms: data.cpu_ms, compute_gpu_ms: data.gpu_ms,
      e2e_cpu_ms: data.cpu_e2e_ms, e2e_gpu_ms: data.gpu_e2e_ms,
      speedup_e2e: data.speedup_e2e, iterations: data.iterations,
      relaxation_launches: data.launches, host_syncs: data.host_syncs,
      edges_scanned_gpu: data.edges_scanned, edges_scanned_cpu: data.cpu_edges_scanned,
      atomics: data.atomics, updates: data.updates, pushes: data.pushes,
      buckets: data.buckets, delta: data.delta, source_id: data.source_id, target_id: data.target_id});
    console.info('GPU configuration:', data.gpu_config);
  }
  document.getElementById('http-time').textContent = number.format(elapsed) + ' ms';
  addDirections(data);
  resultPanel.hidden = false;
  animate.disabled = points.length < 2;
}
showNodes.addEventListener('change', drawNodes);

form.addEventListener('submit', async event => {
  event.preventDefault();
  current?.abort();
  const controller = new AbortController();
  current = controller;
  setPicking(null);
  clearRoute();
  submit.disabled = true;
  status.textContent = 'Đang tìm đường và đối chiếu CPU/GPU…';
  const timeout = setTimeout(() => controller.abort('timeout'), 610000);
  try {
    const source = readPoint('source');
    const target = readPoint('target');
    if (!source || !target) throw new Error('Nhập tọa độ theo dạng vĩ độ, kinh độ.');
    drawEndpoints();
    if (!token.value.trim()) {
      connection.open = true;
      throw new Error('Nhập API token trong phần Kết nối API.');
    }
    const base = apiBase();
    const started = performance.now();
    const response = await fetch(base + '/findpath', {
      method: 'POST', signal: controller.signal,
      headers: {'Content-Type': 'application/json', Authorization: 'Bearer ' + token.value.trim()},
      body: JSON.stringify({source, target, algorithm: fields.algorithm.value, mode: fields.mode.value}),
    });
    const data = await response.json();
    if (controller.signal.aborted) return;
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'HTTP ' + response.status);
    if (!data.verified || data.backend !== 'cuda' || data.unit !== 'm') throw new Error('API OSM chưa xác minh kết quả CUDA.');
    if (!data.found) {
      status.textContent = 'Không có tuyến ô tô giữa hai điểm đã chọn.';
      return;
    }
    if (!data.geometry?.length) throw new Error('API chưa trả tọa độ tuyến.');
    renderRoute(data, source, target, performance.now() - started);
    status.textContent = 'Đã đối chiếu với CPU · Ghép vào đường cách ' +
      data.snap_m.map(value => number.format(Math.round(value)) + ' m').join(' / ');
  } catch (error) {
    if (!controller.signal.aborted) status.textContent = 'Lỗi: ' + error.message;
    else if (controller.signal.reason === 'timeout') status.textContent = 'API hết thời gian phản hồi.';
  } finally {
    clearTimeout(timeout);
    if (current === controller) {
      current = null;
      submit.disabled = false;
    }
  }
});

document.getElementById('route-clear').addEventListener('click', () => {
  current?.abort();
  clearRoute();
  status.textContent = 'Đã xóa tuyến.';
});

animate.addEventListener('click', () => {
  if (frame !== undefined) {
    stopAnimation();
    return;
  }
  if (vehicle) routeLayer.removeLayer(vehicle);
  vehicle = L.circleMarker(points[0], {radius: 7, color: '#fff', fillColor: '#c05210',
    fillOpacity: 1, interactive: false}).addTo(routeLayer);
  const lengths = points.slice(1).map((point, i) => map.distance(points[i], point));
  const metersPerMs = Math.max(lengths.reduce((total, length) => total + length, 0) / 18000, 0.025);
  const start = performance.now();
  let segment = 0;
  let covered = 0;
  animate.textContent = 'Dừng xe';

  function tick(now) {
    const distance = (now - start) * metersPerMs;
    while (segment < lengths.length && distance >= covered + lengths[segment]) {
      covered += lengths[segment++];
    }
    if (segment === lengths.length) {
      vehicle.setLatLng(points.at(-1));
      stopAnimation();
      return;
    }
    const fraction = (distance - covered) / lengths[segment];
    vehicle.setLatLng(points[segment].map((value, axis) =>
      value + fraction * (points[segment + 1][axis] - value)));
    frame = requestAnimationFrame(tick);
  }
  frame = requestAnimationFrame(tick);
});
