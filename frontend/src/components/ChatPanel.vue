<script setup lang="ts">
import { computed } from 'vue'
import ChatInput from '@/components/ChatInput.vue'
import ChatLog from '@/components/ChatLog.vue'
import { useGameStore } from '@/stores/game'

const game = useGameStore()
/** The guesser's own guesses this turn (only they and the drawer can see these). */
const mine = computed(() => [...game.guesses].reverse().slice(0, 4))
</script>

<template>
  <section class="card flex min-h-0 flex-1 flex-col gap-2 p-3" aria-label="Chat and guesses">
    <h2 class="px-1 text-lg font-black">Chat</h2>
    <ChatLog />

    <div v-if="!game.isDrawer && mine.length" class="border-t-2 border-dashed border-ink/15 pt-2">
      <p class="label mb-1 px-1">Your guesses (private)</p>
      <TransitionGroup tag="ul" name="mine" class="flex flex-col gap-1">
        <li v-for="g in mine" :key="g.id" class="flex items-center justify-between gap-2 rounded-lg bg-white px-2 py-1 text-sm">
          <span class="truncate font-bold" :class="g.status === 'wrong' && 'text-ink-soft line-through'">{{ g.text }}</span>
          <span v-if="g.status === 'pending'" class="shrink-0 text-xs font-bold text-ink-soft italic">pending…</span>
          <span v-else-if="g.status === 'correct'" class="shrink-0 animate-stamp font-black text-mint">✓</span>
          <span v-else class="shrink-0 animate-stamp font-black text-coral">✗</span>
        </li>
      </TransitionGroup>
    </div>

    <ChatInput v-if="!game.isDrawer" />
  </section>
</template>

<style scoped>
.mine-enter-active {
  transition: all 240ms cubic-bezier(0.2, 0.9, 0.3, 1.2);
}
.mine-enter-from {
  opacity: 0;
  transform: scale(0.9);
}
</style>
