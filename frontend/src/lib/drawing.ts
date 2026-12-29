import type { Point, StrokeData } from '@/types/protocol'

export const CANVAS_BG = '#ffffff'
export const CANVAS_ASPECT = 4 / 3

export const PALETTE: readonly string[] = [
  '#1f2937', '#ffffff', '#9ca3af', '#ef4444', '#f97316', '#facc15',
  '#22c55e', '#14b8a6', '#3b82f6', '#8b5cf6', '#ec4899', '#92400e',
]

/** Brush widths as a fraction of the canvas width. */
export const BRUSH_SIZES: readonly { label: string; value: number }[] = [
  { label: 'S', value: 0.004 },
  { label: 'M', value: 0.01 },
  { label: 'L', value: 0.02 },
  { label: 'XL', value: 0.045 },
]

export function newStrokeId(): string {
  return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`
}

function px(p: Point, w: number, h: number): [number, number] {
  return [p[0] * w, p[1] * h]
}

function applyStyle(ctx: CanvasRenderingContext2D, stroke: Pick<StrokeData, 'color' | 'size' | 'tool'>, w: number): void {
  const color = stroke.tool === 'eraser' ? CANVAS_BG : stroke.color
  ctx.strokeStyle = color
  ctx.fillStyle = color
  ctx.lineWidth = Math.max(1, stroke.size * w)
  ctx.lineCap = 'round'
  ctx.lineJoin = 'round'
}

/**
 * Draw `stroke.points` starting at index `from` (inclusive). When `from > 0`
 * the segment is connected to the previous point, so chunks received over the
 * network join seamlessly.
 */
export function drawStroke(ctx: CanvasRenderingContext2D, stroke: StrokeData, from: number, w: number, h: number): void {
  const pts = stroke.points
  if (pts.length === 0 || from >= pts.length) return
  applyStyle(ctx, stroke, w)

  if (pts.length === 1) {
    const [x, y] = px(pts[0] as Point, w, h)
    ctx.beginPath()
    ctx.arc(x, y, ctx.lineWidth / 2, 0, Math.PI * 2)
    ctx.fill()
    return
  }

  const start = Math.max(0, from - 1)
  ctx.beginPath()
  const [sx, sy] = px(pts[start] as Point, w, h)
  ctx.moveTo(sx, sy)
  for (let i = start + 1; i < pts.length; i++) {
    const [x, y] = px(pts[i] as Point, w, h)
    ctx.lineTo(x, y)
  }
  ctx.stroke()
}

export function redrawAll(ctx: CanvasRenderingContext2D, strokes: readonly StrokeData[], w: number, h: number): void {
  ctx.save()
  ctx.setTransform(1, 0, 0, 1, 0, 0)
  ctx.fillStyle = CANVAS_BG
  ctx.fillRect(0, 0, ctx.canvas.width, ctx.canvas.height)
  ctx.restore()
  for (const s of strokes) drawStroke(ctx, s, 0, w, h)
}
