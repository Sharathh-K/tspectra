import { useEffect, useState } from 'react';
import { fetchAcquisitions, fetchScene } from '../api/risk';

export function useRiskData() {
  const [acquisitions, setAcquisitions] = useState([]);
  const [requested, setRequested] = useState(null);
  const [scene, setScene] = useState(null);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const latest = acquisitions.at(-1)?.date;
  const date = requested ?? latest;

  useEffect(() => {
    if (latest) return;
    const controller = new AbortController();
    fetchAcquisitions(controller.signal).then(data => {
      if (!controller.signal.aborted) setAcquisitions(data);
    }).catch(e => {
      if (!controller.signal.aborted) setError(e.message);
    });
    return () => controller.abort();
  }, [latest, attempt]);

  useEffect(() => {
    if (!date) return;
    const controller = new AbortController();
    fetchScene(date, latest, controller.signal).then(data => {
      if (!controller.signal.aborted) setScene(data);
    }).catch(e => {
      if (!controller.signal.aborted) setError(e.message);
    });
    return () => controller.abort();
  }, [date, latest, attempt]);

  return { acquisitions, date, scene, error,
    selectDate: value => {
      setError('');
      if (value === date) setAttempt(n => n + 1);
      setRequested(value);
    },
    retry: () => {
      setError('');
      setAttempt(n => n + 1);
    },
  };
}
