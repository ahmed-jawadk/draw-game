<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AppLogo from '@/components/AppLogo.vue'
import PlayerList from '@/components/PlayerList.vue'
import { inviteLink } from '@/lib/identity'
import { useGameStore } from '@/stores/game'

const emit = defineEmits<{ leave: [] }>()
const game = useGameStore()

const copied = ref<'code' | 'link' | null>(null)
const rounds = ref(game.settings.rounds)
const drawTime = ref(game.settings.drawTime)

watch(
  () => game.settings,
  (s) => {
    rounds.value = s.rounds
    drawTime.value = s.drawTime
  },
)

const link = computed(() => inviteLink(game.roomCode ?? ''))
const enoughPlayers = computed(() => game.players.length >= 2)

async function copy(kind: 'code' | 'link'): Promise<void> {
  const text = kind === 'code' ? (game.roomCode ?? '') : link.value
  try {
    await navigator.clipboard.writeText(text)
  } catch {
    // Clipboard API needs a secure context (http://<LAN-IP> isn't one): fall back.
    const ta = document.createElement('textarea')
    ta.value = text
    document.body.appendChild(ta)
    ta.select()
    document.execCommand('copy')
    ta.remove()
  }
  copied.value = kind
  window.setTimeout(() => (copied.value = null), 1500)
}

function pushSettings(): void {
  game.updateSettings({ rounds: rounds.value, drawTime: drawTime.value })
}
</script>

<template>
  <main class="mx-auto flex min-h-dvh max-w-4xl flex-col gap-6 px-4 py-6 sm:py-10">
    <header class="flex items-center justify-between">
      <AppLogo />
      <button class="btn-ghost text-sm" @click="emit('leave')">Leave</button>
    </header>

    <section class="card flex flex-col items-center gap-4 p-6 text-center sm:flex-row sm:justify-between sm:text-left">
      <div>
        <p class="label">Room code</p>
        <button
          class="font-mono text-4xl font-black tracking-[0.25em] transition-transform hover:scale-105"
          title="Copy code"
          @click="copy('code')"
        >
          {{ game.roomCode }}
        </button>
        <p class="h-5 text-xs font-bold text-mint">{{ copied === 'code' ? 'Code copied!' : '' }}</p>
      </div>
      <button class="btn-secondary" @click="copy('link')">
        {{ copied === 'link' ? '✓ Link copied!' : '🔗 Copy invite link' }}
      </button>
    </section>

    <div class="grid gap-6 md:grid-cols-[1fr_1.1fr]">
      <section class="card p-5">
        <h2 class="mb-3 flex items-center justify-between text-lg font-black">
          Players <span class="text-sm font-bold text-ink-soft">{{ game.players.length }}/8</span>
        </h2>
        <PlayerList :show-scores="false" />
      </section>

      <section class="card flex flex-col gap-5 p-5">
        <h2 class="text-lg font-black">Game settings</h2>

        <div>
          <label class="label" for="rounds">Rounds</label>
          <div v-if="game.isHost" class="flex gap-2" role="radiogroup" aria-label="Rounds">
            <button
              v-for="n in 5"
              :key="n"
              class="btn flex-1 px-0"
              :class="rounds === n ? 'bg-grape text-white' : 'bg-paper'"
              role="radio"
              :aria-checked="rounds === n"
              @click="rounds = n; pushSettings()"
            >
              {{ n }}
            </button>
          </div>
          <p v-else id="rounds" class="text-2xl font-black">{{ game.settings.rounds }}</p>
        </div>

        <div>
          <label class="label" for="draw-time">Draw time: <span class="text-ink">{{ drawTime }}s</span></label>
          <input
            v-if="game.isHost"
            id="draw-time"
            v-model.number="drawTime"
            type="range"
            min="30"
            max="120"
            step="10"
            class="w-full accent-coral"
            @change="pushSettings"
          />
          <p v-else class="text-2xl font-black">{{ game.settings.drawTime }}s</p>
        </div>

        <div class="mt-auto">
          <button v-if="game.isHost" class="btn-primary w-full text-lg" :disabled="!enoughPlayers" @click="game.startGame()">
            🚀 Start game
          </button>
          <p v-if="!enoughPlayers" class="mt-2 text-center text-sm font-semibold text-ink-soft">
            Waiting for at least one more player…
          </p>
          <p v-else-if="!game.isHost" class="text-center font-bold text-ink-soft">
            Waiting for the host to start the game…
          </p>
        </div>
      </section>
    </div>
  </main>
</template>
