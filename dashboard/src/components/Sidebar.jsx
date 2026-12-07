import React, { useMemo } from 'react';
import { acres, anomalies, isFlagged, ramp, summarize } from '../layers/risk';

export default function Sidebar({ view, scene, grid, layers, toggle, selected, onSelect }) {
  const {flagged, bins, hits, falseAlarms, misses, valid, labeled} = useMemo(
    () => summarize(grid.cells, scene.threshold), [grid, scene.threshold]);
  const zones = useMemo(() => anomalies(grid.cells, scene.width, scene.threshold, scene.pixel_area_m2),
    [grid, scene]);
  const flaggedAcres = acres(flagged.length, scene.pixel_area_m2);
  const percent = valid ? 100 * flagged.length / valid : 0;
  const active = selected?.id ?? -1;
  const next = flagged.find(d => d.id > active) || flagged[0];
  return <aside>
    <section className="summary" hidden={view !== 'field-map' && view !== 'field-summary'}>
      <div className="kicker">FIELD SUMMARY</div>
      <h2>Predicted stress coverage</h2>
      <div className="big">{percent.toFixed(2)}<small>%</small></div>
      <div className="meter"><span style={{width: percent+'%'}} /></div>
      <p>{flagged.length} predicted flagged pixels · {flaggedAcres.toFixed(2)} acres</p>
      {labeled > 0 && <p>Vs synthetic truth · {hits} true positives · {falseAlarms} false alarms · {misses} misses</p>}
      <p>Flag threshold · {(100 * scene.threshold).toFixed(1)}%</p>
      <div className="risk-legend">Stress probability
        <div className="ramp" style={{background: 'linear-gradient(to right,' +
          ramp.map(rgb => 'rgb(' + rgb.join(',') + ')').join(',') + ')'}}/>
        <div><span>0%</span><span>100%</span></div><small>Grey · No data</small>
      </div>
      <h3>Flagged zones</h3>
      {zones.length === 0 && <p>No flagged zones.</p>}
      <div className="zone-list" role="group" aria-label="Flagged zones">{zones.map((z, i) => <button key={z.peak.id} className="zone inspect" onClick={() => {
        onSelect(z.peak);
        if (view === 'field-summary') window.location.hash = 'pixel-inspector';
      }}>Zone {i + 1} · {z.count} pixels · {z.acres.toFixed(2)} acres<br/>
        Centroid {z.center[1].toFixed(5)}° N, {z.center[0].toFixed(5)}° E<br/>
        Mean probability {(100 * z.probability).toFixed(1)}%</button>)}</div>
      {view === 'field-summary' && <><h3>Probability histogram</h3>
        <ol className="histogram" aria-label="Probability histogram">
          {bins.map((count, i) => <li key={i}><span>{10*i}–{10*i+10}%</span>
            <i aria-hidden="true" style={{width: (100 * count / Math.max(1, ...bins)) + '%'}}/>
            <b>{count}</b></li>)}
        </ol></>}
      {view === 'field-summary' && <dl className="coverage-counts">
        <div><dt>Predicted healthy pixels</dt><dd>{valid - flagged.length}</dd></div>
        <div><dt>Predicted stressed pixels</dt><dd>{flagged.length}</dd></div>
        <div><dt>Area with predictions</dt><dd>{acres(valid, scene.pixel_area_m2).toFixed(2)} acres</dd></div>
        <div><dt>Raster footprint</dt><dd>{acres(grid.cells.length, scene.pixel_area_m2).toFixed(2)} acres</dd></div>
      </dl>}
      {view === 'field-summary' && <p>{scene.model.name} · Trained on {scene.model.trained_on.toLowerCase()}</p>}
    </section>
    <section hidden={view !== 'field-map' && view !== 'map-layers'}><h2>Map layers</h2>
      {Object.entries({image:'Spectral composite',stress:'Stress grid',boundary:'Farm boundary'}).map(([key,label]) =>
        <label className="layer" key={key}><span>{label}</span><input type="checkbox" checked={layers[key]} onChange={() => toggle(key)}/></label>)}
    </section>
    <section hidden={view !== 'field-map' && view !== 'pixel-inspector'}><h2>Pixel inspector</h2>
      {selected ? <div aria-live="polite"><strong className={isFlagged(selected.probability, scene.threshold) ? 'alert' : ''}>
        {selected.probability == null ? 'No prediction' : 'Predicted ' + (isFlagged(selected.probability, scene.threshold) ? 'Stressed' : 'Healthy')}</strong>
        <p>Stress probability · {selected.probability == null ? 'No data' : (100 * selected.probability).toFixed(2) + '%'}
          {selected.label != null && <><br/>Synthetic truth · {selected.label ? 'Stressed' : 'Healthy'}</>}</p>
        <p>Row {selected.row} · Column {selected.col}<br/>{selected.center[1].toFixed(6)}° N, {selected.center[0].toFixed(6)}° E</p></div>
        : <p>Select a cell on the map to inspect its prediction and coordinates.</p>}
      {next && <button className="inspect" onClick={() => onSelect(next)}>{selected ? 'Next flagged pixel' : 'Inspect flagged pixel'}</button>}
    </section>
  </aside>;
}
