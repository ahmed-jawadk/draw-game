<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { useGameStore } from '@/stores/game'

const game = useGameStore()
const list = ref<HTMLDivElement | null>(null)

watch(
  () => game.chat.length,
  async () => {
    const el = list.value
    if (!el) return
    const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 80
    await nextTick()
    if (nearBottom) el.scrollTop = el.scrollHeight
  },
  { flush: 'pre' },
)
</script>

<template>
  <div ref="list" class="min-h-0 flex-1 overflow-y-auto overscroll-contain px-1" role="log" aria-label="Chat">
    <TransitionGroup tag="ul" name="chat" class="flex flex-col gap-1 py-1">
      <li v-for="m in game.chat" :key="m.id" class="text-sm leading-snug">
        <span v-if="m.kind === 'system'" class="font-semibold text-ink-soft italic">{{ m.text }}</span>
        <span
          v-else-if="m.kind === 'correct'"
          class="inline-block rounded-lg border-2 border-mint bg-mint/15 px-2 py-0.5 font-extrabold text-mint"
        >🎉 {{ m.text }}</span>
        <span v-else><span class="font-extrabold">{{ m.name }}:</span> <span class="text-ink-soft">{{ m.text }}</span> <span class="text-coral">✗</span></span>
      </li>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.chat-enter-active {
  transition: all 220ms ease-out;
}
.chat-enter-from {
  opacity: 0;
  transform: translateY(6px);
}
</style>
