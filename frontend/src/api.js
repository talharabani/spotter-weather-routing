// API client. In production the backend URL comes from VITE_API_URL
// (set in Vercel); in development the Vite proxy forwards /api to
// the Django dev server, so the base is empty.
const API_BASE = import.meta.env.VITE_API_URL || ''

export async function planRoutes({ origin, destination, departureTime, loadWeightLb }) {
  const res = await fetch(`${API_BASE}/api/routes/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      origin,
      destination,
      departure_time: departureTime,
      load_weight_lb: loadWeightLb,
    }),
  })
  const data = await res.json()
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`)
  }
  return data
}

export const RISK_COLORS = {
  0: '#22c55e', // Low — green
  1: '#eab308', // Moderate — yellow
  2: '#f97316', // High — orange
  3: '#dc2626', // Severe — red
  4: '#7f1d1d', // No Travel — dark red
}

export const RISK_LABELS = ['Low', 'Moderate', 'High', 'Severe', 'No Travel']

export function formatDuration(minutes) {
  const h = Math.floor(minutes / 60)
  const m = Math.round(minutes % 60)
  return h > 0 ? `${h}h ${m}m` : `${m}m`
}

export function formatEta(iso) {
  const d = new Date(iso)
  return d.toLocaleString(undefined, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}
