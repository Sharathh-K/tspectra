import React from 'react';

const dateFormat = new Intl.DateTimeFormat('en-GB', {
  day:'numeric', month:'short', year:'numeric', timeZone:'UTC',
});
const format = date => dateFormat.format(new Date(date + 'T12:00:00Z'));

export default function Timeline({ acquisitions, date, scene, error, selectDate }) {
  const index = acquisitions.findIndex(acquisition => acquisition.date === date);
  if (index === -1) return null;
  const shown = scene ? acquisitions.find(acquisition => acquisition.date === scene.date) : acquisitions[index];
  return <section className="timeline" aria-label="Field timeline">
    <div className="timeline-heading">
      {acquisitions.length > 1 ? <label htmlFor="acquisition">Acquisition date</label> : <span>Acquisition date</span>}
      <div><time dateTime={shown.date}>{format(shown.date)}</time> {shown.demo && <span className="pill">Synthetic demo data</span>}</div>
    </div>
    {acquisitions.length > 1 && <>
      <input id="acquisition" type="range" min="0" max={acquisitions.length - 1} step="1"
        value={index} aria-valuetext={format(date)} onChange={event =>
          selectDate(acquisitions[Number(event.target.value)].date)}/>
      <div className="timeline-dates" aria-hidden="true">
        <span>{format(acquisitions[0].date)}</span>
        <span>{format(acquisitions.at(-1).date)}</span>
      </div>
    </>}
    {scene?.date !== date && !error && <p role="status">Loading {format(date)}…</p>}
  </section>;
}
