<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { drawStroke, newStrokeId, redrawAll } from '@/lib/drawing'
import { useGameStore } from '@/stores/game'
import type { Point, StrokeData, Tool } from '@/types/protocol'

const props = defineProps<{ enabled: boolean; color: string; size: number; tool: Tool }>()

const FLUSH_MS = 40 // batch outgoing points (~25 messages/s while drawing)
const MAX_CHUNK = 250
const MIN_DIST = 0.0015 // skip points closer than this (normalized units)

const game = useGameStore()
const wrap = ref<HTMLDivElement | null>(null)
const canvas = ref<HTMLCanvasElement | null>(null)

let ctx: CanvasRenderingContext2D | null = null
let cssW = 0
let cssH = 0
let observer: ResizeObserver | null = null
let offDraw: (() => void) | null = null

let current: StrokeData | null = null
let pending: Point[] = []
let flushTimer: number | undefined

function fullRedraw(): void {
  if (ctx) redrawAll(ctx, game.getStrokes(), cssW, cssH)
}

function resize(): void {
  const el = canvas.value
  const box = wrap.value
  if (!el || !box) return
  const rect = box.getBoundingClientRect()
  if (rect.width === 0 || rect.height === 0) return
  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  cssW = rect.width
  cssH = rect.height
  el.width = Math.round(cssW * dpr)
  el.height = Math.round(cssH * dpr)
  ctx = el.getContext('2d')
  ctx?.setTransform(dpr, 0, 0, dpr, 0, 0)
  fullRedraw()
}

function toPoint(e: PointerEvent): Point {
  const rect = canvas.value?.getBoundingClientRect()
  if (!rect) return [0, 0]
  const x = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width))
  const y = Math.min(1, Math.max(0, (e.clientY - rect.top) / rect.height))
  return [Math.round(x * 10000) / 10000, Math.round(y * 10000) / 10000]
}

function flush(): void {
  if (!current || pending.length === 0) return
  while (pending.length) game.sendStrokeChunk(current, pending.splice(0, MAX_CHUNK))
}

function onPointerDown(e: PointerEvent): void {
  if (!props.enabled || !ctx || (e.pointerType === 'mouse' && e.button !== 0)) return
  e.preventDefault()
  try {
    canvas.value?.setPointerCapture(e.pointerId) // keep receiving moves if the finger leaves the canvas
  } catch {
    /* some browsers throw for pointers that already ended; drawing still works without capture */
  }
  const p = toPoint(e)
  current = { id: newStrokeId(), color: props.color, size: props.size, tool: props.tool, points: [p] }
  game.localStrokeStart(current)
  drawStroke(ctx, current, 0, cssW, cssH)
  pending = [p]
  window.clearInterval(flushTimer)
  flushTimer = window.setInterval(flush, FLUSH_MS)
}

function onPointerMove(e: PointerEvent): void {
  if (!current || !ctx) return
  const events = typeof e.getCoalescedEvents === 'function' ? e.getCoalescedEvents() : [e]
  const from = current.points.length
  for (const ev of events.length ? events : [e]) {
    const p = toPoint(ev)
    const last = current.points[current.points.length - 1]
    if (last && Math.hypot(p[0] - last[0], p[1] - last[1]) < MIN_DIST) continue
    current.points.push(p)
    pending.push(p)
  }
  if (current.points.length > from) drawStroke(ctx, current, from, cssW, cssH)
}

function endStroke(): void {
  if (!current) return
  flush()
  window.clearInterval(flushTimer)
  current = null
}

watch(
  () => props.enabled,
  (on) => {
    if (!on) endStroke()
  },
)

onMounted(() => {
  observer = new ResizeObserver(resize)
  if (wrap.value) observer.observe(wrap.value)
  resize()
  offDraw = game.onDraw((ev) => {
    if (!ctx) return
    if (ev.kind === 'reset') fullRedraw()
    else drawStroke(ctx, ev.stroke, ev.from, cssW, cssH)
  })
})

onBeforeUnmount(() => {
  endStroke()
  observer?.disconnect()
  offDraw?.()
})
</script>

<template>
  <div ref="wrap" class="relative aspect-[4/3] w-full overflow-hidden rounded-2xl border-2 border-ink bg-white shadow-pop">
    <canvas
      ref="canvas"
      class="absolute inset-0 size-full touch-none select-none [-webkit-touch-callout:none]"
      :class="enabled ? 'cursor-crosshair' : 'cursor-default'"
      :aria-label="enabled ? 'Drawing canvas' : 'Live drawing'"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="endStroke"
      @pointercancel="endStroke"
      @lostpointercapture="endStroke"
    />
    <slot />
  </div>
</template>
