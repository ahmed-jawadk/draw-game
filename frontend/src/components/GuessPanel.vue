<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import GuessCard from '@/components/GuessCard.vue'
import { useGameStore } from '@/stores/game'

const game = useGameStore()

// Newest on top.
const cards = computed(() => [...game.guesses].reverse())
const canMark = computed(() => game.phase === 'drawing' && game.isDrawer)

/**
 * A new card is inserted on top and pushes the others down. A tap aimed at a
 * card during that slide could land on a different card, and marks are final.
 * So the ✓/✗ buttons ignore taps until the list has settled.
 */
const SETTLE_MS = 400
const settling = ref(false)
let settleTimer: number | undefined
watch(
  () => game.guesses.length,
  (now, before) => {
    if (now <= before) return
    settling.value = true
    window.clearTimeout(settleTimer)
    settleTimer = window.setTimeout(() => (settling.value = false), SETTLE_MS)
  },
)
onBeforeUnmount(() => window.clearTimeout(settleTimer))
</script>

<template>
  <section class="card flex min-h-0 flex-1 flex-col p-3" aria-label="Guesses">
    <header class="mb-3 flex items-center justify-between px-1">
      <h2 class="text-lg font-black">Guesses</h2>
      <span
        class="rounded-full border-2 border-ink px-2.5 py-0.5 text-sm font-black tabular-nums transition-colors"
        :class="game.pendingCount > 0 ? 'bg-coral text-white' : 'bg-white text-ink-soft'"
        aria-live="polite"
      >
        {{ game.pendingCount }} to judge
      </span>
    </header>
    <div class="-mx-1 min-h-0 flex-1 overflow-y-auto overscroll-contain px-1 pb-1">
      <p v-if="!cards.length" class="py-8 text-center text-sm font-semibold text-ink-soft">
        {{ game.phase === 'drawing' ? 'Guesses will pop up here. You decide what counts!' : 'Waiting for the turn to start…' }}
      </p>
      <TransitionGroup tag="div" name="card" class="flex flex-col gap-2">
        <GuessCard v-for="g in cards" :key="g.id" :guess="g" :can-mark="canMark"
          :locked="settling" @mark="(ok) => game.markGuess(g.id, ok)" />
      </TransitionGroup>
    </div>
  </section>
</template>

<style scoped>
.card-move,
.card-enter-active {
  transition: all 280ms cubic-bezier(0.2, 0.9, 0.3, 1.2);
}
.card-enter-from {
  opacity: 0;
  transform: translateY(-14px) scale(0.92);
}
</style>
