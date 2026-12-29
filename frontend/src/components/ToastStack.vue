<script setup lang="ts">
import { useGameStore } from '@/stores/game'

const game = useGameStore()
const toneClass = {
  info: 'bg-paper text-ink',
  error: 'bg-coral text-white',
  success: 'bg-mint text-white',
} as const
</script>

<template>
  <div class="pointer-events-none fixed inset-x-0 bottom-[calc(1rem+env(safe-area-inset-bottom,0px))] z-50 flex flex-col items-center gap-2 px-4" aria-live="polite">
    <TransitionGroup name="toast">
      <div
        v-for="t in game.toasts"
        :key="t.id"
        class="rounded-xl border-2 border-ink px-4 py-2 text-sm font-bold shadow-pop-sm"
        :class="toneClass[t.tone]"
      >
        {{ t.text }}
      </div>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.toast-enter-active,
.toast-leave-active {
  transition: all 220ms cubic-bezier(0.2, 0.9, 0.3, 1.2);
}
.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(12px) scale(0.95);
}
</style>
