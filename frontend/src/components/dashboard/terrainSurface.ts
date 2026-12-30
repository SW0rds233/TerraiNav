import { adaptiveSampler } from '@/features/detail/localSurface'
import type { LocalData } from '@/features/detail/localTypes'
import { qualityTypes, sample, type Scores, type TerrainResult } from './terrainGrid'

export const bands = {
  field: ['#1b64cb', '#10b9cc', '#26d4a1', '#f4d454', '#ff863e', '#f2344c'],
  classic: ['#00ff00', '#ffff00', '#ff0000'],
}
export type Palette = keyof typeof bands
type ScoreSurface = 'continuous' | 'raw' | 'lines'
export type Surface = ScoreSurface | 'quality'

// Categorical data stays inside each cell; never interpolate it as a probability.
export function qualityImage(result: TerrainResult) {
  const canvas = document.createElement('canvas')
  const unit = 64
  canvas.width = result.cols * unit
  canvas.height = result.rows * unit
  const ctx = canvas.getContext('2d')!
  ctx.strokeStyle = 'rgba(28, 35, 53, .46)'
  ctx.lineWidth = 2
  for (const cell of result.cells) {
    const x = cell.col * unit, y = cell.row * unit
    const layer = result.local?.layers[cell.id]
    if (layer) {
      const [w,h] = layer.image_size
      for (const child of layer.children) {
        const [l,t,r,b] = child.pixel_window
        const left = x+Math.round(l*unit/w), top = y+Math.round(t*unit/h)
        const dx = x+Math.round(r*unit/w)-left, dy = y+Math.round(b*unit/h)-top
        ctx.fillStyle = qualityTypes[child.quality!].color
        ctx.fillRect(left,top,dx,dy)
        if (child.score == null) {
          ctx.save()
          ctx.beginPath()
          ctx.rect(left,top,dx,dy)
          ctx.clip()
          ctx.beginPath()
          for (let i = 0; i < dx+dy; i+=7) {
            ctx.moveTo(left,top+i)
            ctx.lineTo(left+i,top)
          }
          ctx.stroke()
          ctx.restore()
        }
      }
      continue
    }
    ctx.fillStyle = qualityTypes[cell.quality].color
    ctx.fillRect(x, y, unit, unit)
    if (cell.score != null) continue
    ctx.beginPath()
    for (let i = 0; i < unit; i += 8) {
      ctx.moveTo(x, y + i)
      ctx.lineTo(x + i, y)
      ctx.moveTo(x + i, y + unit)
      ctx.lineTo(x + unit, y + i)
    }
    ctx.stroke()
  }
  return canvas.toDataURL()
}

function paletteTable(palette: Palette) {
  const rgb = bands[palette].map(hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16)))
  return Array.from({ length: 1001 }, (_, i) => {
    const pos = i * (rgb.length - 1) / 1000
    const from = Math.min(Math.floor(pos), rgb.length - 2)
    return rgb[from]!.map((v, k) => v + (rgb[from + 1]![k]! - v) * (pos - from))
  })
}

// The raster is tied to the snapshot. Pan/zoom, opacity and the comparison
// divider only transform the cached overlay. No per-frame heatmap synthesis.
export function surfaceImage(values: Scores, mode: ScoreSurface, palette: Palette, size: [number, number], hatchMissing = false, local?: LocalData) {
  const canvas = document.createElement('canvas')
  const ratio = Math.min(1, 1600 / Math.max(...size))
  const width = canvas.width = Math.max(1, Math.round(size[0] * ratio))
  const height = canvas.height = Math.max(1, Math.round(size[1] * ratio))
  const ctx = canvas.getContext('2d')!
  const pixels = ctx.createImageData(width, height)
  const table = paletteTable(palette)
  const read = local?.stats ? adaptiveSampler(values, local.layers) : (y: number, x: number, raw: boolean) => sample(values,y,x,raw)
  const previous = new Int8Array(width).fill(-1)
  const rows = values.length, cols = values[0]!.length
  for (let y = 0; y < height; y++) {
    let left = -1
    for (let x = 0; x < width; x++) {
      const v = read((y + 0.5) * rows / height, (x + 0.5) * cols / width, mode === 'raw')
      if (v == null) {
        // In split view the hatch must be clipped with its own revision.
        if (hatchMissing) {
          const i = (y * width + x) * 4
          const stripe = (x + y) % 9 < 2
          pixels.data[i] = stripe ? 151 : 13
          pixels.data[i + 1] = stripe ? 173 : 22
          pixels.data[i + 2] = stripe ? 193 : 38
          pixels.data[i + 3] = 240
        }
        left = previous[x] = -1
        continue
      }
      const band = Math.floor(v / 10)
      const line = mode === 'lines' && ((left !== -1 && left !== band) ||
        (previous[x] !== -1 && previous[x] !== band))
      left = previous[x] = band
      const color = table[Math.min(1000, Math.max(0, Math.round(v * 10)))]!
      const i = (y * width + x) * 4
      for (let k = 0; k < 3; k++) pixels.data[i + k] = line ? 255 : color[k]!
      pixels.data[i + 3] = mode === 'lines' && !line ? 145 : 255
    }
  }
  ctx.putImageData(pixels, 0, 0)
  return canvas.toDataURL()
}
