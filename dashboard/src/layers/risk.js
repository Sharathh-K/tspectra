export const isFlagged = (probability, threshold) => probability != null && probability >= threshold;
export const acres = (count, area) => count * area / 4046.8564224;

export function summarize(cells, threshold) {
  const flagged = [], bins = Array(10).fill(0);
  let hits = 0, falseAlarms = 0, misses = 0, valid = 0, labeled = 0;
  for (const cell of cells) {
    if (cell.probability == null) continue;
    valid++;
    if (cell.label != null) labeled++;
    bins[Math.min(9, Math.floor(cell.probability * 10))]++;
    if (isFlagged(cell.probability, threshold)) {
      flagged.push(cell);
      if (cell.label === 1) hits++;
      else if (cell.label === 0) falseAlarms++;
    } else if (cell.label === 1) misses++;
  }
  return {flagged, bins, hits, falseAlarms, misses, valid, labeled};
}

export function anomalies(cells, width, threshold, area) {
  const seen = new Set(), zones = [];
  for (const cell of cells) {
    if (seen.has(cell.id) || !isFlagged(cell.probability, threshold)) continue;
    const queue = [cell];
    seen.add(cell.id);
    let peak = cell, sum = 0, lon = 0, lat = 0;
    for (let i = 0; i < queue.length; i++) {
      const current = queue[i];
      sum += current.probability;
      lon += current.center[0];
      lat += current.center[1];
      if (current.probability > peak.probability) peak = current;
      for (let dr = -1; dr <= 1; dr++) {
        for (let dc = -1; dc <= 1; dc++) {
          const col = current.col + dc;
          if (col < 0 || col >= width) continue;
          const neighbor = cells[(current.row + dr) * width + col];
          if (neighbor && !seen.has(neighbor.id) && isFlagged(neighbor.probability, threshold)) {
            seen.add(neighbor.id);
            queue.push(neighbor);
          }
        }
      }
    }
    const count = queue.length;
    zones.push({count, acres: acres(count, area), center: [lon/count, lat/count],
      probability: sum/count, peak});
  }
  return zones.sort((a, b) => b.count - a.count);
}

// Light yellow to deep red. The legend uses the same stops as the map.
export const ramp = [[255, 237, 160], [254, 178, 76], [240, 59, 32], [128, 0, 38]];
export function riskColor(p) {
  if (p == null) return [128, 128, 128, 200];
  const t = p * (ramp.length - 1), lo = Math.floor(t), hi = Math.ceil(t);
  return [...ramp[lo].map((v, i) => Math.round(v + (ramp[hi][i] - v) * (t-lo))), 200];
}
