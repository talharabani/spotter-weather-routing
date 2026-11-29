import { useMemo, useState } from 'react'
import 'leaflet/dist/leaflet.css'
import RouteMap from './components/RouteMap'
import { RISK_COLORS, RISK_LABELS, formatDuration, formatEta, planRoutes } from './api'

function defaultDeparture() {
  const d = new Date(Date.now() + 2 * 60 * 60 * 1000)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function RiskBadge({ level }) {
  return (
    <span
      className="badge"
      style={{ backgroundColor: RISK_COLORS[level], color: level === 1 ? '#422006' : '#fff' }}
    >
      {RISK_LABELS[level]}
    </span>
  )
}

export default function App() {
  const [origin, setOrigin] = useState('Dallas, TX')
  const [destination, setDestination] = useState('Oklahoma City, OK')
  const [departure, setDeparture] = useState(defaultDeparture)
  const [load, setLoad] = useState(35000)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const [selectedRouteId, setSelectedRouteId] = useState(0)
  const [forecastHour, setForecastHour] = useState(0)

  const selectedRoute = useMemo(
    () => result?.routes.find((r) => r.id === selectedRouteId) ?? result?.routes[0],
    [result, selectedRouteId],
  )

  const forecastDate = useMemo(() => {
    const d = new Date(Date.now() + forecastHour * 60 * 60 * 1000)
    return d.toLocaleString(undefined, {
      weekday: 'short',
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
    })
  }, [forecastHour])

  async function onSubmit(e) {
    e.preventDefault()
    setLoading(true)
    setError('')
    setResult(null)
    try {
      const data = await planRoutes({
        origin,
        destination,
        departureTime: new Date(departure).toISOString(),
        loadWeightLb: Number(load),
      })
      setResult(data)
      setSelectedRouteId(data.routes.find((r) => r.recommended)?.id ?? 0)
      setForecastHour(0)
    } catch (err) {
      setError(err.message || 'Something went wrong.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="page">
      <header>
        <h1>Weather-Aware Truck Routing</h1>
        <p className="subtitle">
          Pick the safest route for your load — weather risk checked every 10
          miles at your estimated arrival time.
        </p>
      </header>

      <form className="card form" onSubmit={onSubmit}>
        <label>
          Origin
          <input value={origin} onChange={(e) => setOrigin(e.target.value)} required placeholder="Dallas, TX" />
        </label>
        <label>
          Destination
          <input value={destination} onChange={(e) => setDestination(e.target.value)} required placeholder="Oklahoma City, OK" />
        </label>
        <label>
          Departure date &amp; time
          <input type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} required />
        </label>
        <label>
          Load weight (lb)
          <input
            type="number"
            min="0"
            max="100000"
            step="500"
            value={load}
            onChange={(e) => setLoad(e.target.value)}
            required
          />
        </label>
        <button type="submit" disabled={loading}>
          {loading ? 'Planning routes…' : 'Plan my route'}
        </button>
      </form>

      {loading && (
        <p className="status">
          Planning… geocoding your places, routing 3 options, then checking
          weather at every 10-mile checkpoint (about 10 seconds).
        </p>
      )}
      {error && <p className="error">Error: {error}</p>}

      {result && (
        <>
          <section className="card slider-card">
            <div className="slider-head">
              <strong>Weather forecast slider</strong>
              <span>
                +{forecastHour}h — {forecastDate}
              </span>
            </div>
            <input
              type="range"
              min="0"
              max="48"
              step="1"
              value={forecastHour}
              onChange={(e) => setForecastHour(Number(e.target.value))}
              aria-label="Forecast hour, 0 to 48 hours from now"
            />
            <p className="hint">
              Checkpoint colours and the heatmap show the weather risk at the
              selected forecast hour. The checkpoint table below always shows
              the risk at each checkpoint&apos;s estimated arrival time.
            </p>
          </section>

          <section className="routes">
            {result.routes.map((route) => (
              <button
                key={route.id}
                className={`route-card ${route.id === selectedRoute?.id ? 'selected' : ''} ${route.recommended ? 'recommended' : ''}`}
                onClick={() => setSelectedRouteId(route.id)}
              >
                <span className="route-title">
                  {route.name}
                  {route.recommended && <span className="rec-badge">★ Recommended</span>}
                </span>
                <span className="route-stats">
                  {route.distance_miles} mi · {formatDuration(route.duration_min)}
                </span>
                <span className="route-risk">
                  Severe: <b>{route.summary.severe_miles} mi</b> · High:{' '}
                  <b>{route.summary.high_miles} mi</b> · No Travel:{' '}
                  <b>{route.summary.no_travel_miles} mi</b>
                </span>
                <span className="route-risk">
                  Avg risk: <b>{route.summary.average_risk}</b> · Worst:{' '}
                  <b>{route.summary.max_risk_label}</b>
                </span>
              </button>
            ))}
          </section>

          <RouteMap
            result={result}
            selectedRouteId={selectedRoute?.id ?? 0}
            onSelectRoute={setSelectedRouteId}
            forecastHour={forecastHour}
          />

          <section className="legend card">
            <strong>Risk legend</strong>
            <span className="legend-items">
              {RISK_LABELS.map((label, i) => (
                <span key={label} className="legend-item">
                  <i style={{ backgroundColor: RISK_COLORS[i] }} />
                  {label}
                </span>
              ))}
            </span>
            <span className="legend-note">
              Green route = recommended. Click a route card or a polyline to
              inspect it. Load: {Number(result.load_weight_lb).toLocaleString()} lb ·
              Departure: {formatEta(result.departure_time)}
            </span>
          </section>

          {selectedRoute && (
            <section className="card">
              <h2>
                Checkpoints — {selectedRoute.name} (every 10 miles, risk at
                estimated arrival time)
              </h2>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Mile</th>
                      <th>ETA</th>
                      <th>Wind</th>
                      <th>Rain</th>
                      <th>Snow</th>
                      <th>Risk</th>
                      <th>Why</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selectedRoute.checkpoints.map((cp, i) => (
                      <tr key={i}>
                        <td>{cp.mile}</td>
                        <td>{formatEta(cp.eta)}</td>
                        <td>{cp.wind_mph} mph</td>
                        <td>{cp.rain_in_hr} in/hr</td>
                        <td>{cp.snow_in_hr} in/hr</td>
                        <td>
                          <RiskBadge level={cp.risk} />
                        </td>
                        <td>{cp.risk_reasons?.join('; ')}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          <details className="card">
            <summary>How risk is calculated (from the assessment brief)</summary>
            <table className="thresholds">
              <thead>
                <tr>
                  <th>Condition</th>
                  <th>Low</th>
                  <th>Moderate</th>
                  <th>High</th>
                  <th>Severe</th>
                  <th>No Travel</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Wind</td>
                  <td>&lt;25 mph</td>
                  <td>25–34</td>
                  <td>35–44</td>
                  <td>45–54</td>
                  <td>≥55 mph</td>
                </tr>
                <tr>
                  <td>Rain</td>
                  <td>&lt;0.10 in/hr</td>
                  <td>0.10–0.25</td>
                  <td>0.25–0.50</td>
                  <td>0.50–1.00</td>
                  <td>&gt;1.00</td>
                </tr>
                <tr>
                  <td>Snow</td>
                  <td>&lt;0.5 in/hr</td>
                  <td>0.5–1.0</td>
                  <td>1.0–2.0</td>
                  <td>2.0–3.0</td>
                  <td>&gt;3.0</td>
                </tr>
              </tbody>
            </table>
            <p>
              Load rules: ≥55 mph wind → No Travel for any load; 45–54 mph
              with a load over 30,000 lb → No Travel; 35–44 mph with a load
              over 40,000 lb → Severe. Recommendation prefers fewest Severe
              miles, then fewest High miles, then lowest average risk, then
              shortest travel time (No-Travel miles rank before Severe miles,
              since a No-Travel segment cannot be driven at all).
            </p>
            <p>
              Weather is sampled every 10 miles along each route (the brief
              says “every 10 / 25 / 50 miles”; 10-mile sampling includes the
              25- and 50-mile points as checkpoints). Checkpoint ETAs assume
              constant speed along the route. Routing: OSRM; geocoding:
              Nominatim; weather: Open-Meteo.
            </p>
          </details>
        </>
      )}

      <footer>
        <p>
          Built for the Spotter Full Stack Developer assessment · React +
          Django · Routing by OSRM, geocoding by Nominatim, weather by
          Open-Meteo
        </p>
      </footer>
    </div>
  )
}
