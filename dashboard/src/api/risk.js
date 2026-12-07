const inference = import.meta.env.MODE === 'inference';
const apiMode = inference || import.meta.env.MODE === 'api';
const apiBase = (import.meta.env.VITE_API_URL || (apiMode ? '/api' : '')).replace(/\/$/, '');

export const defaultModel = 'spectral-transformer';
export const modelOptions = { [defaultModel]: 'SpectralTransformer', hybridsn: 'HybridSN' };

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

export async function fetchScene(date, latest, model, signal) {
  let path;
  if (apiBase) {
    const query = new URLSearchParams();
    if (date !== latest) query.set('date', date);
    if (model !== defaultModel) query.set('model', model);
    path = apiBase + (inference ? '/risk/inference' : '/risk') + (query.size ? '?' + query : '');
  } else if (model === 'hybridsn') {
    path = '/mock/risk-hybridsn-' + date + '.json';
  } else {
    path = date === latest ? '/mock/risk.json' : '/mock/risk-' + date + '.json';
  }
  const scene = await request(path, signal, 'Scene');
  if (scene.model?.name !== modelOptions[model]) {
    throw new Error('The scene did not contain predictions from ' + modelOptions[model] + '.');
  }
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
