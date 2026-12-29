<script setup lang="ts">
import { computed } from 'vue'
import AppLogo from '@/components/AppLogo.vue'
import { useGameStore } from '@/stores/game'

const emit = defineEmits<{ leave: [] }>()
const game = useGameStore()

const ranked = computed(() => (game.standings.length ? game.standings : [...game.players].sort((a, b) => b.score - a.score)))
// Podium order on screen: 2nd, 1st, 3rd.
const podium = computed(() =>
  [
    { place: 2, player: ranked.value[1], height: 'h-28', color: 'bg-sky', medal: '🥈' },
    { place: 1, player: ranked.value[0], height: 'h-40', color: 'bg-sun', medal: '🥇' },
    { place: 3, player: ranked.value[2], height: 'h-20', color: 'bg-coral', medal: '🥉' },
  ].filter((p) => p.player !== undefined),
)
const rest = computed(() => ranked.value.slice(3))
</script>

<template>
  <main class="mx-auto flex min-h-dvh max-w-2xl flex-col items-center gap-8 px-4 py-8">
    <AppLogo />
    <h1 class="animate-pop-in text-4xl font-black sm:text-5xl">Game over!</h1>

    <div class="flex w-full items-end justify-center gap-3 sm:gap-5">
      <div
        v-for="slot in podium"
        :key="slot.place"
        class="flex w-28 animate-reveal flex-col items-center sm:w-36"
        :style="{ animationDelay: `${(3 - slot.place) * 250}ms` }"
      >
        <span class="text-4xl" :class="slot.place === 1 && 'animate-float'">{{ slot.medal }}</span>
        <p class="mt-1 w-full truncate text-center text-lg font-black">{{ slot.player?.name }}</p>
        <p class="mb-2 text-sm font-bold text-ink-soft tabular-nums">{{ slot.player?.score }} pts</p>
        <div
          class="flex w-full items-start justify-center rounded-t-2xl border-2 border-b-0 border-ink pt-2 text-3xl font-black shadow-pop"
          :class="[slot.height, slot.color]"
        >
          {{ slot.place }}
        </div>
      </div>
    </div>

    <ol v-if="rest.length" class="card w-full max-w-md divide-y-2 divide-ink/10 px-4 py-2">
      <li v-for="(p, i) in rest" :key="p.id" class="flex items-center justify-between py-2 font-bold">
        <span><span class="mr-2 text-ink-soft">{{ i + 4 }}.</span>{{ p.name }}</span>
        <span class="tabular-nums">{{ p.score }} pts</span>
      </li>
    </ol>

    <div class="flex flex-col items-center gap-3">
      <button v-if="game.isHost" class="btn-primary px-8 text-lg" @click="game.playAgain()">🔁 Play again</button>
      <p v-else class="font-bold text-ink-soft">Waiting for the host to start a new game…</p>
      <button class="btn-ghost text-sm" @click="emit('leave')">Leave room</button>
    </div>
  </main>
</template>
