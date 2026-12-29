<script setup lang="ts">
import { computed, ref } from 'vue'
import AppLogo from '@/components/AppLogo.vue'
import ChatPanel from '@/components/ChatPanel.vue'
import DrawingCanvas from '@/components/DrawingCanvas.vue'
import GuessPanel from '@/components/GuessPanel.vue'
import PlayerList from '@/components/PlayerList.vue'
import Timer from '@/components/Timer.vue'
import Toolbar from '@/components/Toolbar.vue'
import TurnReveal from '@/components/TurnReveal.vue'
import WordChoice from '@/components/WordChoice.vue'
import WordDisplay from '@/components/WordDisplay.vue'
import { BRUSH_SIZES, PALETTE } from '@/lib/drawing'
import { LANDSCAPE_PHONE, useMediaQuery } from '@/lib/media'
import { useGameStore } from '@/stores/game'
import type { Tool } from '@/types/protocol'

const emit = defineEmits<{ leave: [] }>()
const game = useGameStore()

const color = ref(PALETTE[0] ?? '#1f2937')
const size = ref(BRUSH_SIZES[1]?.value ?? 0.01)
const tool = ref<Tool>('pen')

// Phone held sideways: canvas on the left (fits the height), tools + guesses on the right.
const landscapePhone = useMediaQuery(LANDSCAPE_PHONE)
const showToolbar = computed(() => game.isDrawer && game.phase === 'drawing')

function confirmLeave(): void {
  if (window.confirm('Leave this game?')) emit('leave')
}
</script>

<template>
  <!--
    Desktop (lg):        players | canvas | guesses/chat.
    Phone, portrait:     header, canvas, toolbar, guesses/chat, players — stacked.
    Phone, landscape:    header / canvas (fits the screen height) | toolbar + guesses/chat / players.
  -->
  <main
    class="mx-auto grid max-w-350 gap-3 p-3 sm:gap-4 sm:p-4 lg:h-dvh lg:grid-cols-[250px_minmax(0,1fr)_330px] lg:grid-rows-[auto_minmax(0,1fr)]
      landscape-phone:h-auto landscape-phone:grid-cols-[auto_minmax(0,1fr)] landscape-phone:grid-rows-none landscape-phone:gap-2 landscape-phone:p-2"
  >
    <header class="card flex items-center gap-3 px-3 py-2 lg:col-span-3 landscape-phone:col-span-2 landscape-phone:py-1">
      <div class="hidden sm:block landscape-phone:hidden"><AppLogo /></div>
      <div class="shrink-0 rounded-xl border-2 border-ink bg-grape px-2 py-1 text-xs font-black text-white sm:px-3 sm:text-sm">
        Round {{ game.round }}/{{ game.totalRounds }}
      </div>
      <div class="min-w-0 flex-1"><WordDisplay /></div>
      <Timer />
      <button class="btn-ghost hidden px-3 py-1.5 text-sm sm:inline-flex" @click="confirmLeave">Leave</button>
    </header>

    <aside
      class="order-4 lg:order-0 lg:min-h-0 lg:overflow-y-auto landscape-phone:order-0 landscape-phone:col-span-2 landscape-phone:row-start-3"
      aria-label="Players"
    >
      <div class="card p-3">
        <h2 class="mb-2 px-1 text-lg font-black">Players</h2>
        <PlayerList compact />
      </div>
      <button class="btn-ghost mt-3 w-full text-sm sm:hidden" @click="confirmLeave">Leave game</button>
    </aside>

    <section
      class="order-2 flex min-h-0 flex-col gap-3 lg:order-0 lg:justify-center landscape-phone:order-0 landscape-phone:col-start-1 landscape-phone:row-start-2"
      aria-label="Canvas"
    >
      <div class="mx-auto w-full lg:max-w-[calc((100dvh-220px)*4/3)] landscape-phone:w-[calc((100dvh-96px)*4/3)] landscape-phone:max-w-none">
        <DrawingCanvas :enabled="showToolbar" :color="color" :size="size" :tool="tool">
          <Transition name="overlay">
            <WordChoice v-if="game.phase === 'choosing'" />
            <TurnReveal v-else-if="game.phase === 'reveal'" />
          </Transition>
        </DrawingCanvas>
      </div>
      <div v-if="showToolbar && !landscapePhone" class="mx-auto w-full lg:max-w-[calc((100dvh-220px)*4/3)]">
        <Toolbar v-model:color="color" v-model:size="size" v-model:tool="tool" @undo="game.undo()" @clear="game.clearCanvas()" />
      </div>
    </section>

    <aside
      class="order-3 flex min-h-80 flex-col gap-3 lg:order-0 lg:min-h-0
        landscape-phone:order-0 landscape-phone:col-start-2 landscape-phone:row-start-2 landscape-phone:h-[calc(100dvh-96px)] landscape-phone:min-h-0 landscape-phone:overflow-y-auto landscape-phone:overscroll-contain landscape-phone:*:shrink-0"
      aria-label="Guesses and chat"
    >
      <Toolbar
        v-if="showToolbar && landscapePhone"
        v-model:color="color"
        v-model:size="size"
        v-model:tool="tool"
        stacked
        @undo="game.undo()"
        @clear="game.clearCanvas()"
      />
      <template v-if="game.isDrawer">
        <GuessPanel class="landscape-phone:min-h-48" />
        <div class="flex max-h-56 min-h-0 flex-col lg:max-h-[35%] landscape-phone:h-56"><ChatPanel /></div>
      </template>
      <ChatPanel v-else class="landscape-phone:min-h-64" />
    </aside>
  </main>
</template>

<style scoped>
.overlay-enter-active,
.overlay-leave-active {
  transition: opacity 250ms ease;
}
.overlay-enter-from,
.overlay-leave-to {
  opacity: 0;
}
/* A fading-out overlay must not swallow the drawer's first stroke. */
.overlay-leave-active {
  pointer-events: none;
}
</style>
