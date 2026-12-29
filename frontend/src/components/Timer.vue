<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useGameStore } from '@/stores/game'

const game = useGameStore()
const now = ref(Date.now())
let handle: number | undefined

onMounted(() => {
  handle = window.setInterval(() => (now.value = Date.now()), 200)
})
onBeforeUnmount(() => window.clearInterval(handle))

const remainingMs = computed(() => (game.deadline === null ? 0 : Math.max(0, game.deadline - now.value)))
const seconds = computed(() => Math.ceil(remainingMs.value / 1000))
const fraction = computed(() => (game.phaseDuration > 0 ? Math.min(1, remainingMs.value / game.phaseDuration) : 0))
const urgent = computed(() => game.phase === 'drawing' && seconds.value <= 10)

const R = 20
const C = 2 * Math.PI * R
</script>

<template>
  <div class="relative size-14 shrink-0" :class="urgent && 'animate-wiggle'" role="timer" :aria-label="`${seconds} seconds left`">
    <svg viewBox="0 0 48 48" class="size-full -rotate-90">
      <circle cx="24" cy="24" :r="R" fill="white" stroke="currentColor" stroke-width="4" class="text-ink/10" />
      <circle
        cx="24"
        cy="24"
        :r="R"
        fill="none"
        stroke-width="4"
        stroke-linecap="round"
        :stroke-dasharray="C"
        :stroke-dashoffset="C * (1 - fraction)"
        class="transition-[stroke-dashoffset] duration-200 ease-linear"
        :class="urgent ? 'stroke-coral' : 'stroke-grape'"
      />
    </svg>
    <span class="absolute inset-0 flex items-center justify-center text-lg font-black tabular-nums" :class="urgent && 'text-coral'">
      {{ game.deadline === null ? '–' : seconds }}
    </span>
  </div>
</template>
