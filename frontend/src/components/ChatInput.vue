<script setup lang="ts">
import { computed, ref } from 'vue'
import { useGameStore } from '@/stores/game'

const MAX_GUESS = 60
const game = useGameStore()
const text = ref('')

const disabledReason = computed(() => {
  if (game.isDrawer) return "You're drawing — judge the guesses!"
  if (game.phase !== 'drawing') return 'Wait for the drawing to start…'
  if (game.hasGuessed) return 'You already got it! 🎉'
  return ''
})

function submit(): void {
  const value = text.value.trim()
  if (!value || disabledReason.value) return
  game.sendGuess(value)
  text.value = ''
}
</script>

<template>
  <form class="flex gap-2" @submit.prevent="submit">
    <input
      v-model="text"
      class="input min-w-0 py-2"
      :maxlength="MAX_GUESS"
      :disabled="!!disabledReason"
      :placeholder="disabledReason || 'Type your guess…'"
      aria-label="Your guess"
      autocomplete="off"
      enterkeyhint="send"
    />
    <button type="submit" class="btn-primary shrink-0 px-4 py-2" :disabled="!!disabledReason || !text.trim()">Guess</button>
  </form>
</template>
