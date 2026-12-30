// The split belongs to the viewport. The crop belongs to the projected image,
// which may extend beyond either edge while the user pans or zooms.
export function comparisonClips(mapWidth: number, split: number, west: number, east: number) {
  const fraction = (mapWidth * split / 100 - west) / Math.max(east - west, 1)
  const left = 100 * Math.max(0, Math.min(1, fraction))
  return { before: 'inset(0 ' + (100 - left) + '% 0 0)', after: 'inset(0 0 0 ' + left + '%)' }
}

export function changeLabel(old: number | null, next: number | null) {
  if (old === next) return ''
  return (old ?? '—') + ' → ' + (next ?? '—')
}
