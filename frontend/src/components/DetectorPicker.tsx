import { useEffect, useState } from 'react'
import { api } from '../api'
import type { DetectorName, Detectors } from '../types'

const FALLBACK: DetectorName[] = ['yolox_nano', 'yolox_tiny', 'yolox_s', 'yolox_m']

/** Choix du détecteur, avec les chiffres mesurés par scripts/benchmark_detectors.py. */
export function DetectorPicker({ value, onChange }: { value: DetectorName; onChange: (d: DetectorName) => void }) {
  const [data, setData] = useState<Detectors | null>(null)
  useEffect(() => { api.detectors().then(setData).catch(() => {}) }, [])
  const b = data?.benchmark
  return (
    <fieldset className="text-sm">
      <legend className="mb-1 font-semibold">Detector</legend>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {(data?.models.map((m) => m.name) ?? FALLBACK).map((name) => {
          const m = data?.models.find((x) => x.name === name)
          return (
            <button key={name} type="button" disabled={!!m && !m.local && !data?.allow_download} aria-pressed={value === name} onClick={() => onChange(name)}
              className={`rounded-lg border-2 p-2 text-left transition-colors ${value === name ? 'border-ink bg-white' : 'border-rule bg-white/60 hover:border-graphite'}`}>
              <span className="block font-display font-bold">{m?.label ?? name}</span>
              {m && <span className="block text-xs text-graphite">{m.size_mb} MB · {m.local ? 'Local' : data?.allow_download ? 'Download' : 'Unavailable'}<br />mAP50 {m.map50 ?? '–'}</span>}
            </button>
          )
        })}
      </div>
      {b && <p className="mt-1 text-xs text-graphite">Measured on {b.images} images ({b.dataset}, {b.instances} road objects, {b.cpu_cores} CPU cores). Use it to compare models, not as road performance.</p>}
    </fieldset>
  )
}
