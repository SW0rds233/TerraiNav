const home = '/dashboard/map-analysis'

export function returnPath(value: unknown) {
  if (typeof value !== 'string') return home
  return /^\/dashboard\/(map-analysis|terrain-analysis|history|settings|tutorial)(?:[?#].*)?$/.test(value)
    ? value : home
}
