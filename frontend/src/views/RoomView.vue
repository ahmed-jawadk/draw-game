<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRouter } from 'vue-router'
import AppLogo from '@/components/AppLogo.vue'
import GameScreen from '@/components/GameScreen.vue'
import Lobby from '@/components/Lobby.vue'
import Scoreboard from '@/components/Scoreboard.vue'
import { loadSession } from '@/lib/identity'
import { useGameStore } from '@/stores/game'

const props = defineProps<{ code: string }>()
const game = useGameStore()
const router = useRouter()

const name = ref(game.myName)
const joining = ref(false)
const error = ref('')
const needsName = ref(false)

async function join(): Promise<void> {
  if (!name.value.trim()) return
  joining.value = true
  error.value = ''
  try {
    const code = await game.joinRoom(props.code, name.value)
    needsName.value = false
    if (code !== props.code) await router.replace({ name: 'room', params: { code } })
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Could not join.'
    needsName.value = true
  } finally {
    joining.value = false
  }
}

function init(): void {
  if (game.roomCode === props.code.toUpperCase() && game.playerId) return
  // Refresh / returning tab: resume silently. Fresh invite link: ask for a name first.
  if (loadSession(props.code) && game.myName) void join()
  else needsName.value = true
}

function leave(): void {
  game.leaveRoom()
  void router.push({ name: 'home' })
}

onMounted(init)
watch(() => props.code, init)
// Back button / edge-swipe-back must not silently drop a player out of a game.
onBeforeRouteLeave((to) => {
  if (!game.roomCode || to.name === 'room') return true
  if (!window.confirm('Leave this game?')) return false
  game.leaveRoom()
  return true
})

// Each screen (lobby → game → podium) starts at the top: on small phones the
// previous screen is often scrolled down (e.g. to reach the Start button).
const screen = computed(() => (game.phase === 'lobby' ? 'lobby' : game.phase === 'game_over' ? 'over' : 'game'))
watch(screen, () => window.scrollTo({ top: 0 }))

// The room vanished under us (server restart, etc.): go back home.
watch(
  () => game.roomCode,
  (code, previous) => {
    if (previous && !code && !joining.value) void router.push({ name: 'home' })
  },
)
</script>

<template>
  <div v-if="needsName" class="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-6 px-5">
    <div class="text-center"><AppLogo size="lg" /></div>
    <form class="card space-y-4 p-6" @submit.prevent="join">
      <p class="text-center font-bold">
        You're invited to room <span class="rounded-md bg-sun px-2 py-0.5 font-mono tracking-widest">{{ code.toUpperCase() }}</span>
      </p>
      <div>
        <label class="label" for="invite-name">Your nickname</label>
        <input id="invite-name" v-model="name" class="input" maxlength="20" placeholder="e.g. Picasso" autofocus />
      </div>
      <button class="btn-primary w-full text-lg" :disabled="!name.trim() || joining">{{ joining ? 'Joining…' : 'Join game' }}</button>
      <p v-if="error" class="animate-pop-in text-center text-sm font-bold text-coral" role="alert">{{ error }}</p>
      <RouterLink to="/" class="block text-center text-sm font-semibold text-ink-soft underline">Back to home</RouterLink>
    </form>
  </div>

  <div v-else-if="!game.roomCode" class="flex min-h-dvh items-center justify-center text-lg font-bold text-ink-soft">Connecting…</div>

  <Lobby v-else-if="game.phase === 'lobby'" @leave="leave" />
  <Scoreboard v-else-if="game.phase === 'game_over'" @leave="leave" />
  <GameScreen v-else @leave="leave" />
</template>
