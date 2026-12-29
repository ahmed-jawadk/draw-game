<script setup lang="ts">
import { useGameStore } from '@/stores/game'

const game = useGameStore()
</script>

<template>
  <div class="absolute inset-0 z-10 flex flex-col items-center justify-center gap-4 bg-cream/90 p-4 backdrop-blur-sm">
    <template v-if="game.isDrawer && game.wordOptions">
      <p class="text-xl font-black sm:text-2xl">Choose a word to draw</p>
      <div class="flex flex-wrap justify-center gap-3">
        <button
          v-for="(w, i) in game.wordOptions"
          :key="w"
          class="btn animate-pop-in bg-white px-5 py-3 text-lg capitalize hover:bg-sun sm:text-xl"
          :style="{ animationDelay: `${i * 70}ms` }"
          @click="game.chooseWord(i)"
        >
          {{ w }}
        </button>
      </div>
      <p class="text-sm font-semibold text-ink-soft">A word is picked for you when the timer runs out.</p>
    </template>
    <template v-else>
      <span class="animate-float text-5xl" aria-hidden="true">🤔</span>
      <p class="text-center text-xl font-black">
        <span class="text-grape">{{ game.drawer?.name ?? 'The drawer' }}</span> is choosing a word…
      </p>
    </template>
  </div>
</template>
