import { useEffect } from 'react'
import L from 'leaflet'
import { HeatLayer } from 'leaflet.heat'
import {
  CircleMarker,
  MapContainer,
  Polyline,
  Popup,
  TileLayer,
  useMap,
} from 'react-leaflet'
import { RISK_COLORS, RISK_LABELS } from '../api'

/** Fit the map to the selected route whenever it changes. */
function FitBounds({ route }) {
  const map = useMap()
  useEffect(() => {
    if (!route) return
    const latlngs = route.coordinates.map(([lon, lat]) => [lat, lon])
    map.fitBounds(L.latLngBounds(latlngs).pad(0.15))
  }, [map, route])
  return null
}

/** Weather heat layer along the selected route's corridor.
 *  Intensity = risk level (0-4) at the slider's forecast hour, so the
 *  heatmap moves with the 0-48h slider. */
function CorridorHeatLayer({ checkpoints, forecastHour }) {
  const map = useMap()
  useEffect(() => {
    if (!checkpoints?.length) return
    const points = checkpoints.map((cp) => [
      cp.lat,
      cp.lon,
      Math.max(0.05, (cp.risk_series?.[forecastHour] ?? 0) / 4),
    ])
    const layer = new HeatLayer(points, {
      radius: 28,
      blur: 18,
      maxZoom: 10,
      gradient: {
        0.0: '#22c55e',
        0.25: '#eab308',
        0.5: '#f97316',
        0.75: '#dc2626',
        1.0: '#7f1d1d',
      },
    })
    layer.addTo(map)
    return () => {
      map.removeLayer(layer)
    }
  }, [map, checkpoints, forecastHour])
  return null
}

export default function RouteMap({
  result,
  selectedRouteId,
  onSelectRoute,
  forecastHour,
}) {
  const routes = result.routes
  const selected = routes.find((r) => r.id === selectedRouteId) ?? routes[0]
  const center = [result.origin.lat, result.origin.lon]

  return (
    <MapContainer
      center={center}
      zoom={6}
      style={{ height: '560px', width: '100%', borderRadius: '12px' }}
      scrollWheelZoom
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <FitBounds route={selected} />
      <CorridorHeatLayer checkpoints={selected.checkpoints} forecastHour={forecastHour} />

      {routes.map((route) => {
        const isSelected = route.id === selected.id
        const color = route.recommended
          ? '#16a34a'
          : isSelected
            ? '#2563eb'
            : '#94a3b8'
        return (
          <Polyline
            key={route.id}
            positions={route.coordinates.map(([lon, lat]) => [lat, lon])}
            pathOptions={{
              color,
              weight: isSelected ? 6 : 4,
              opacity: isSelected ? 1 : 0.75,
            }}
            eventHandlers={{ click: () => onSelectRoute(route.id) }}
          >
            <Popup>
              <strong>{route.name}</strong>
              {route.recommended && ' — Recommended'}
              <br />
              {route.distance_miles} mi · {Math.round(route.duration_min / 60)}h{' '}
              {Math.round(route.duration_min % 60)}m
              <br />
              Severe: {route.summary.severe_miles} mi · High:{' '}
              {route.summary.high_miles} mi · No Travel:{' '}
              {route.summary.no_travel_miles} mi
            </Popup>
          </Polyline>
        )
      })}

      {/* Origin / destination */}
      <CircleMarker
        center={[result.origin.lat, result.origin.lon]}
        radius={9}
        pathOptions={{ color: '#1d4ed8', fillColor: '#3b82f6', fillOpacity: 1 }}
      >
        <Popup>
          <strong>Origin</strong>
          <br />
          {result.origin.name}
        </Popup>
      </CircleMarker>
      <CircleMarker
        center={[result.destination.lat, result.destination.lon]}
        radius={9}
        pathOptions={{ color: '#166534', fillColor: '#22c55e', fillOpacity: 1 }}
      >
        <Popup>
          <strong>Destination</strong>
          <br />
          {result.destination.name}
        </Popup>
      </CircleMarker>

      {/* Checkpoints on the selected route, coloured by risk at the
          slider's forecast hour. */}
      {selected.checkpoints.map((cp, i) => {
        const level = cp.risk_series?.[forecastHour] ?? cp.risk
        return (
          <CircleMarker
            key={i}
            center={[cp.lat, cp.lon]}
            radius={7}
            pathOptions={{
              color: '#fff',
              weight: 1.5,
              fillColor: RISK_COLORS[level],
              fillOpacity: 0.95,
            }}
          >
            <Popup>
              <strong>
                Mile {cp.mile} — {RISK_LABELS[level]}
              </strong>
              <br />
              ETA: {new Date(cp.eta).toLocaleString()}
              <br />
              Wind: {cp.wind_mph} mph · Rain: {cp.rain_in_hr} in/hr · Snow:{' '}
              {cp.snow_in_hr} in/hr
              <br />
              {cp.risk_reasons?.join('; ')}
              {cp.weather_unavailable && (
                <>
                  <br />
                  <em>Weather data unavailable for this checkpoint.</em>
                </>
              )}
            </Popup>
          </CircleMarker>
        )
      })}
    </MapContainer>
  )
}
