<script setup lang="ts">
import { ref } from 'vue'
import { vTap } from '@/lib/tap'
import type { GuessView } from '@/types/protocol'

const props = defineProps<{ guess: GuessView; canMark: boolean; locked?: boolean }>()
const emit = defineEmits<{ mark: [correct: boolean] }>()

// One judgement per card: ignore a second tap while the server confirms the first.
const sent = ref(false)
function mark(correct: boolean): void {
  if (sent.value || props.locked) return
  sent.value = true
  emit('mark', correct)
  // If the judgement got lost (e.g. connection drop), let the drawer try again.
  window.setTimeout(() => (sent.value = false), 3000)
}
</script>

<template>
  <article
    class="relative flex items-center gap-3 rounded-xl border-2 border-ink bg-white p-3 shadow-pop-sm transition-colors duration-300"
    :class="[
      props.guess.status === 'pending' && props.guess.isMatch && 'animate-glow border-mint bg-mint/10',
      props.guess.status === 'correct' && 'bg-mint/15',
      props.guess.status === 'wrong' && 'bg-ink/5 opacity-70',
    ]"
  >
    <div class="min-w-0 flex-1">
      <p class="truncate text-xs font-extrabold tracking-wide text-ink-soft uppercase">{{ guess.playerName }}</p>
      <p class="text-lg leading-tight font-bold break-words" :class="guess.status === 'wrong' && 'line-through decoration-coral decoration-2'">
        {{ guess.text }}
      </p>
      <p v-if="guess.status === 'pending' && guess.isMatch" class="mt-0.5 text-xs font-extrabold text-mint">★ Exact match</p>
    </div>

    <div v-if="guess.status === 'pending' && canMark" class="flex shrink-0 gap-2">
      <button
        class="flex size-12 items-center justify-center rounded-xl border-2 border-ink bg-mint text-2xl font-black text-white shadow-pop-sm transition-transform active:translate-0.5 active:shadow-none"
        :aria-label="`Mark ${guess.text} correct`"
        :disabled="props.locked || sent"
        v-tap="() => mark(true)"
      >✓</button>
      <button
        class="flex size-12 items-center justify-center rounded-xl border-2 border-ink bg-coral text-2xl font-black text-white shadow-pop-sm transition-transform active:translate-0.5 active:shadow-none"
        :aria-label="`Mark ${guess.text} wrong`"
        :disabled="props.locked || sent"
        v-tap="() => mark(false)"
      >✗</button>
    </div>
    <span v-else-if="guess.status === 'pending'" class="shrink-0 text-sm font-bold text-ink-soft italic">pending…</span>
    <span
      v-else
      class="flex size-10 shrink-0 animate-stamp items-center justify-center rounded-full border-2 border-ink text-xl font-black text-white"
      :class="guess.status === 'correct' ? 'bg-mint' : 'bg-coral'"
      :aria-label="guess.status"
    >{{ guess.status === 'correct' ? '✓' : '✗' }}</span>
  </article>
</template>
