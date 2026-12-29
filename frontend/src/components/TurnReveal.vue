<script setup lang="ts">
import { computed } from 'vue'
import { useGameStore } from '@/stores/game'

const game = useGameStore()

const reasonText = computed(() => {
  switch (game.lastTurn?.reason) {
    case 'all_guessed':
      return 'Everyone got it!'
    case 'drawer_left':
      return 'The drawer left the game'
    default:
      return "Time's up!"
  }
})

const gains = computed(() => {
  const points = game.lastTurn?.pointsGained ?? {}
  return game.players
    .map((p) => ({ id: p.id, name: p.name, points: points[p.id] ?? 0 }))
    .sort((a, b) => b.points - a.points)
})
</script>

<template>
  <div class="absolute inset-0 z-10 flex flex-col items-center justify-center gap-3 bg-ink/75 p-4 text-center text-white backdrop-blur-[2px]">
    <p class="animate-pop-in text-sm font-extrabold tracking-widest text-sun uppercase">{{ reasonText }}</p>
    <p class="text-sm font-bold opacity-80">The word was</p>
    <p
      v-if="game.lastTurn?.word"
      class="animate-reveal rounded-2xl border-2 border-ink bg-sun px-6 py-2 text-3xl font-black text-ink capitalize shadow-pop sm:text-5xl"
    >
      {{ game.lastTurn.word }}
    </p>
    <p v-else class="text-2xl font-black">—</p>
    <ul class="mt-2 flex max-w-md flex-wrap justify-center gap-2">
      <li
        v-for="(g, i) in gains"
        :key="g.id"
        class="animate-pop-in rounded-full border-2 border-white/30 px-3 py-1 text-sm font-bold"
        :class="g.points > 0 ? 'bg-mint text-white' : 'bg-white/10'"
        :style="{ animationDelay: `${200 + i * 60}ms` }"
      >
        {{ g.name }} <span class="tabular-nums">+{{ g.points }}</span>
      </li>
    </ul>
  </div>
</template>
