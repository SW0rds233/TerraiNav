import L from 'leaflet'
import type { Bounds } from './facilities'
import type { Cell, Position } from './inspectionPlan'

export function extent(b: Bounds): L.LatLngBoundsExpression {
  return [[b.south, b.west], [b.north, b.east]]
}

// Avoid Leaflet's string-to-HTML conversion for model output and user-entered names.
export function badge(layer: L.LayerGroup, position: Position, label: string, kind: string,
                      click?: () => void, title = label) {
  const text = document.createElement('span')
  text.textContent = label
  const marker = L.marker(position, {
    icon: L.divIcon({ className: 'tn-badge ' + kind, iconSize: [0, 0], html: text }),
    title, interactive: !!click, keyboard: !!click, bubblingMouseEvents: false,
    zIndexOffset: kind.includes('active') ? 1000 : 0,
  }).addTo(layer)
  if (click) marker.on('click', click)
}

const hatch = 'data:image/svg+xml,' + encodeURIComponent(
  '<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96"><defs>' +
  '<pattern id="p" width="8" height="8" patternUnits="userSpaceOnUse">' +
  '<path d="M0 8L8 0" stroke="#a6b7c9" opacity=".38"/></pattern></defs>' +
  '<rect width="100%" height="100%" fill="#0d1626" opacity=".85"/>' +
  '<rect width="100%" height="100%" fill="url(#p)"/></svg>')

export function gridCell(group: L.LayerGroup, cell: Cell, grid: boolean, active: boolean,
                         marked: boolean, onClick: (position: Position) => void, showMissing = true, showMissingLabel = true) {
  const bounds: L.LatLngBoundsExpression = [cell.nw, cell.se]
  if (showMissing && cell.missing) L.imageOverlay(hatch, bounds, { zIndex: 4 }).addTo(group)
  const rect = L.rectangle(bounds, {
    stroke: grid || active, color: active ? '#fff' : '#deeffb',
    weight: active ? 2.5 : 1, opacity: active ? 1 : 0.45,
    fill: true, fillColor: '#5ce6d6', fillOpacity: active ? 0.14 : marked ? 0.075 : 0,
    bubblingMouseEvents: false,
  }).addTo(group)
  rect.on('click', (event: L.LeafletMouseEvent) => onClick([event.latlng.lat, event.latlng.lng]))
  if (showMissing && showMissingLabel && cell.missing) {
    const label = cell.missing.includes('影像') ? '缺图' : cell.missing === '证据不足' ? '待复核'
      : cell.missing === '处理失败' ? '失败' : '缺失'
    badge(group, cell.center, label, 'muted')
  }
  return rect
}

export function routeLine(group: L.LayerGroup, points: Position[], color: string, dashed = false, opacity = 1) {
  if (points.length < 2) return
  const options = { interactive: false, dashArray: dashed ? '8 6' : undefined }
  L.polyline(points, { ...options, weight: 7, color: '#060b14', opacity: 0.63 * opacity }).addTo(group)
  L.polyline(points, { ...options, weight: 3.5, color, opacity }).addTo(group)
}
