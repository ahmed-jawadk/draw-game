<script setup lang="ts">
import { computed } from 'vue'
import { useGameStore } from '@/stores/game'

const props = withDefaults(defineProps<{ showScores?: boolean; compact?: boolean }>(), { showScores: true, compact: false })
const game = useGameStore()

const AVATAR_COLORS = ['bg-coral', 'bg-sun', 'bg-mint', 'bg-sky', 'bg-grape', 'bg-pink-400', 'bg-orange-400', 'bg-lime-400']

const rows = computed(() => {
  const list = [...game.players]
  if (props.showScores) list.sort((a, b) => b.score - a.score)
  return list
})

function colorFor(id: string): string {
  let h = 0
  for (const ch of id) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return AVATAR_COLORS[h % AVATAR_COLORS.length] ?? 'bg-sun'
}
</script>

<template>
  <TransitionGroup tag="ul" name="plist" class="flex flex-col gap-2" :class="compact ? 'lg:gap-2' : ''">
    <li
      v-for="(p, i) in rows"
      :key="p.id"
      class="flex items-center gap-3 rounded-xl border-2 px-3 py-2 transition-colors duration-300"
      :class="[
        p.hasGuessed ? 'border-mint bg-mint/15' : p.isDrawer ? 'border-ink bg-sun/40' : 'border-ink/15 bg-white',
        !p.connected && 'opacity-50',
      ]"
    >
      <span v-if="showScores" class="w-5 text-right text-sm font-black text-ink-soft">{{ i + 1 }}</span>
      <span
        class="flex size-9 shrink-0 items-center justify-center rounded-full border-2 border-ink text-sm font-black text-ink"
        :class="colorFor(p.id)"
        aria-hidden="true"
      >
        {{ p.name.slice(0, 1).toUpperCase() }}
      </span>
      <div class="min-w-0 flex-1">
        <p class="flex min-w-0 items-center gap-1.5 font-bold">
          <span class="min-w-0 truncate">{{ p.name }}</span>
          <span v-if="p.id === game.playerId" class="shrink-0 text-xs font-semibold text-ink-soft">(you)</span>
        </p>
        <p class="flex flex-wrap gap-x-2 text-xs font-semibold whitespace-nowrap text-ink-soft">
          <span v-if="p.isHost">👑 host</span>
          <span v-if="!p.connected">offline…</span>
          <span v-if="showScores" class="tabular-nums">{{ p.score }} pts</span>
        </p>
      </div>
      <span v-if="p.isDrawer" class="text-xl" title="Drawing" aria-label="Drawing">✏️</span>
      <span
        v-else-if="p.hasGuessed"
        class="flex size-7 animate-stamp items-center justify-center rounded-full border-2 border-ink bg-mint text-sm font-black text-white"
        title="Guessed the word"
        aria-label="Guessed the word"
      >✓</span>
    </li>
  </TransitionGroup>
</template>

<style scoped>
.plist-move,
.plist-enter-active,
.plist-leave-active {
  transition: all 300ms cubic-bezier(0.2, 0.9, 0.3, 1.1);
}
.plist-enter-from,
.plist-leave-to {
  opacity: 0;
  transform: translateX(-12px);
}
.plist-leave-active {
  position: absolute;
}
</style>
