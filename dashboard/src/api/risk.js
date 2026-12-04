export const apiBase = (import.meta.env.VITE_API_URL || (import.meta.env.MODE === 'api' ? '/api' : '')).replace(/\/$/, '');

export async function fetchScene(signal) {
  const response = await fetch(apiBase ? apiBase + '/risk' : '/mock/risk.json', { signal });
  if (!response.ok) throw new Error('Scene request failed (' + response.status + ').');
  const scene = await response.json();
  if (scene.crs !== 'EPSG:4326' || scene.labels.length !== scene.width * scene.height ||
      scene.probabilities?.length !== scene.labels.length ||
      !Number.isFinite(scene.threshold) || scene.threshold < 0 || scene.threshold > 1 ||
      !scene.probabilities.every(p => p === null || (Number.isFinite(p) && p >= 0 && p <= 1)) ||
      scene.corners.length !== (scene.width + 1) * (scene.height + 1)) {
    throw new Error('The scene grid is incomplete or uses an unsupported CRS.');
  }
  return scene;
}
