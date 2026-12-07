import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { modelOptions } from './api/risk';
import { useRiskData } from './hooks/useRiskData';
import { geometry } from './layers/geometry';
import FieldMap from './components/FieldMap';
import Navigation, { destinations } from './components/Navigation';
import Sidebar from './components/Sidebar';
import Timeline from './components/Timeline';
import './styles.css';

function currentView() {
  return destinations.find(([id]) => id === window.location.hash.slice(1)) || destinations[0];
}

function App() {
  const [[view, title], setView] = useState(currentView);
  useEffect(() => {
    const navigate = () => {
      setView(currentView());
      window.scrollTo(0, 0);
      document.getElementById('view-heading')?.focus({preventScroll:true});
    };
    window.addEventListener('hashchange', navigate);
    return () => window.removeEventListener('hashchange', navigate);
  }, []);
  const { scene, error, retry, model, selectModel, acquisitions, date, selectDate } = useRiskData();
  const grid = useMemo(() => scene && geometry(scene), [scene]);
  const [layers, setLayers] = useState({image:true, stress:true, boundary:true});
  const [selection, setSelection] = useState(null);
  const sceneDate = scene?.date;
  const selected = selection && selection.date === sceneDate ? grid.cells[selection.id] ?? null : null;
  const onSelect = useCallback(cell => setSelection(cell ? {date:sceneDate, id:cell.id} : null), [sceneDate]);
  const activeModel = scene?.model.name;
  const modelPending = activeModel !== modelOptions[model];

  return <div className="app-shell">
    <Navigation active={view} ready={Boolean(scene)}/>
    <main>
      <div className="heading">
        <div><div className="kicker">FIELD OPERATIONS</div><h1 id="view-heading" tabIndex={-1}>{title}</h1></div>
      </div>
      <Timeline {...{acquisitions, date, scene, error}} selectDate={value => {
        if (value !== date) setSelection(null);
        selectDate(value);
      }}/>
      {error && <p className="scene-error" role="alert">{error} <button onClick={retry}>Retry</button></p>}
      {!scene && !error && !date && <p role="status">Loading field…</p>}
      {scene && <>
          <div className="workspace" data-view={view}>
            <section className="map-card" hidden={view === 'field-summary'} aria-label="Field map">
              <div className="map-heading">
                <div><div className="kicker">FIELD MAP</div><h2>{scene.field}</h2></div>
                <div className="model-control">
                  <label htmlFor="field-model">Model</label>
                  <select id="field-model" value={model} onChange={event => selectModel(event.target.value)}
                    aria-describedby={modelPending ? 'model-status' : undefined}>
                    {Object.entries(modelOptions).map(([value, label]) =>
                      <option key={value} value={value}>{label}</option>)}
                  </select>
                  {modelPending && <p id="model-status" role="status">
                    {error ? `Showing ${activeModel}` : `Loading ${modelOptions[model]}… Showing ${activeModel}`}
                  </p>}
                </div>
              </div>
              <FieldMap key={grid.boundary.flat().join(',')} {...{scene, grid, layers, selected, onSelect}}/>
            </section>
            <Sidebar view={view} {...{scene, grid, layers, selected, onSelect}}
              toggle={key => setLayers(prev => ({...prev, [key]:!prev[key]}))}/>
          </div>
          <footer>{[[scene.width+' × '+scene.height,'Raster grid'],[Number(scene.pixel_area_m2.toFixed(2))+' m²','Pixel area'],
            [scene.band_count,'Spectral bands'],[scene.source_crs,'Source projection']].map(([value,label]) =>
              <div key={label}><small>{label}</small><strong>{value}</strong></div>)}</footer>
        </>}
    </main>
  </div>;
}
createRoot(document.getElementById('root')).render(<App/>);
