const inference = import.meta.env.MODE === 'inference';
const apiMode = inference || import.meta.env.MODE === 'api';
const apiBase = (import.meta.env.VITE_API_URL || (apiMode ? '/api' : '')).replace(/\/$/, '');

async function request(url, signal, label) {
  const response = await fetch(url, { signal });
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    throw new Error(label + ' request failed (' + response.status + ').' +
      (typeof detail === 'string' ? ' ' + detail : ''));
  }
  return response.json();
}

export async function fetchAcquisitions(signal) {
  const data = await request(apiBase
    ? apiBase + '/acquisitions' + (inference ? '?source=inference' : '')
    : '/mock/acquisitions.json', signal, 'Timeline');
  const acquisitions = apiBase ? data : data.map(date => ({date, demo:true}));
  if (!acquisitions.length) throw new Error('No field acquisitions are available.');
  return acquisitions;
}

export async function fetchScene(date, latest, signal) {
  const path = apiBase
    ? apiBase + (inference ? '/risk/inference' : '/risk') + (date === latest ? '' : '?date=' + date)
    : date === latest ? '/mock/risk.json' : '/mock/risk-' + date + '.json';
  const scene = await request(path, signal, 'Scene');
  if (scene.date !== date || scene.crs !== 'EPSG:4326' ||
      scene.labels?.length !== scene.width * scene.height ||
      scene.probabilities?.length !== scene.labels.length ||
      !Number.isFinite(scene.pixel_area_m2) || scene.pixel_area_m2 <= 0 ||
      !Number.isFinite(scene.threshold) || scene.threshold < 0 || scene.threshold > 1 ||
      !scene.probabilities.every(p => p === null || (Number.isFinite(p) && p >= 0 && p <= 1)) ||
      scene.corners?.length !== (scene.width + 1) * (scene.height + 1)) {
    throw new Error('The acquisition date or georeferenced scene grid is invalid.');
  }
  return scene;
}
