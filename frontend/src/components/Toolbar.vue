<script setup lang="ts">
import { BRUSH_SIZES, PALETTE } from '@/lib/drawing'
import { vTap } from '@/lib/tap'
import type { Tool } from '@/types/protocol'

defineProps<{ color: string; size: number; tool: Tool; stacked?: boolean }>()
const emit = defineEmits<{
  'update:color': [value: string]
  'update:size': [value: number]
  'update:tool': [value: Tool]
  undo: []
  clear: []
}>()

function pickColor(c: string): void {
  emit('update:color', c)
  emit('update:tool', 'pen')
}
</script>

<template>
  <div class="card flex flex-wrap items-center gap-x-4 gap-y-3 p-3">
    <div class="grid grid-cols-6 gap-2" :class="!stacked && 'sm:grid-cols-12 sm:gap-1.5'" role="radiogroup" aria-label="Colors">
      <button
        v-for="c in PALETTE"
        :key="c"
        class="size-9 rounded-full border-2 border-ink transition-transform hover:scale-110 active:scale-90 sm:pointer-fine:size-8"
        :class="tool === 'pen' && color === c ? 'scale-110 ring-4 ring-grape/50' : ''"
        :style="{ backgroundColor: c }"
        role="radio"
        :aria-checked="tool === 'pen' && color === c"
        :aria-label="`Color ${c}`"
        v-tap="() => pickColor(c)"
      />
    </div>

    <div class="flex items-center gap-1.5" role="radiogroup" aria-label="Brush size">
      <button
        v-for="s in BRUSH_SIZES"
        :key="s.value"
        class="flex size-11 items-center justify-center rounded-lg border-2 border-ink transition-colors active:scale-95 sm:pointer-fine:size-9"
        :class="size === s.value ? 'bg-sun' : 'bg-white hover:bg-sun/30'"
        role="radio"
        :aria-checked="size === s.value"
        :aria-label="`Brush ${s.label}`"
        v-tap="() => emit('update:size', s.value)"
      >
        <span class="rounded-full bg-ink" :style="{ width: `${4 + s.value * 400}px`, height: `${4 + s.value * 400}px` }" />
      </button>
    </div>

    <div class="ml-auto flex items-center gap-1.5">
      <button
        class="btn min-h-11 min-w-11 px-3 py-1.5 text-sm sm:pointer-fine:min-h-0 sm:pointer-fine:min-w-0"
        :class="tool === 'eraser' ? 'bg-grape text-white' : 'bg-white'"
        :aria-pressed="tool === 'eraser'"
        title="Eraser"
        v-tap="() => emit('update:tool', tool === 'eraser' ? 'pen' : 'eraser')"
      >
        🧽 <span class="hidden sm:inline">Eraser</span>
      </button>
      <button class="btn-ghost min-h-11 min-w-11 px-3 py-1.5 text-sm sm:pointer-fine:min-h-0 sm:pointer-fine:min-w-0" title="Undo last stroke" v-tap="() => emit('undo')">↩️ <span class="hidden sm:inline">Undo</span></button>
      <button class="btn-ghost min-h-11 min-w-11 px-3 py-1.5 text-sm sm:pointer-fine:min-h-0 sm:pointer-fine:min-w-0" title="Clear canvas" v-tap="() => emit('clear')">🗑️ <span class="hidden sm:inline">Clear</span></button>
    </div>
  </div>
</template>
