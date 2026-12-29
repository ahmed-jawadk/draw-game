<script setup lang="ts">
import { computed } from 'vue'
import { useGameStore } from '@/stores/game'

const game = useGameStore()

/**
 * The real word (drawer / reveal) or the mask (guessers), split into words so a
 * multi-word answer only wraps *between* words on narrow screens.
 */
const words = computed(() => {
  const text = game.word ?? game.mask ?? ''
  let index = 0
  return text
    .split(' ')
    .filter(Boolean)
    .map((w) => w.split('').map((ch) => ({ ch, i: index++ })))
})
const label = computed(() => {
  if (game.phase === 'choosing') return game.isDrawer ? 'Pick a word' : `${game.drawer?.name ?? 'Someone'} is choosing…`
  if (game.phase === 'reveal') return 'The word was'
  if (game.isDrawer) return 'Draw this'
  if (game.hasGuessed) return 'You got it!'
  return `Guess the word · ${game.wordLength} letters`
})
</script>

<template>
  <div class="flex min-w-0 flex-col items-center">
    <p class="label mb-0.5 max-w-full truncate">{{ label }}</p>
    <div
      v-if="words.length"
      class="flex flex-wrap justify-center gap-x-3 gap-y-1 sm:gap-x-4"
      :aria-label="game.word ?? `${game.wordLength} letter word`"
    >
      <span v-for="(word, w) in words" :key="w" class="flex gap-x-1 sm:gap-x-1.5">
        <span
          v-for="{ ch, i } in word"
          :key="i"
          class="flex h-7 min-w-3 items-end justify-center font-mono text-lg font-black uppercase sm:h-8 sm:min-w-6 sm:text-2xl"
          :class="[
            !game.word && ch === '_' ? 'border-b-[3px] border-ink' : '',
            game.phase === 'reveal' && 'animate-reveal text-grape',
          ]"
          :style="game.phase === 'reveal' ? { animationDelay: `${i * 40}ms` } : undefined"
        >
          {{ ch === '_' ? '' : ch }}
        </span>
      </span>
    </div>
    <div v-else class="h-8" />
  </div>
</template>
