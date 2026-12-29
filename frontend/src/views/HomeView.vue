<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppLogo from '@/components/AppLogo.vue'
import { useGameStore } from '@/stores/game'

const game = useGameStore()
const router = useRouter()

const MAX_NAME = 20
const name = ref(game.myName)
const code = ref('')
const busy = ref(false)
const error = ref('')

const nameOk = computed(() => name.value.trim().length > 0 && name.value.trim().length <= MAX_NAME)
const codeOk = computed(() => /^[A-Za-z0-9]{6}$/.test(code.value.trim()))

/** Accept either a raw code or a pasted invite link. */
function onCodeInput(e: Event): void {
  const value = (e.target as HTMLInputElement).value
  const match = value.match(/room\/([A-Za-z0-9]{6})/)
  code.value = (match?.[1] ?? value).replace(/[^A-Za-z0-9]/g, '').slice(0, 6).toUpperCase()
}

async function create(): Promise<void> {
  if (!nameOk.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    const roomCode = await game.createRoom(name.value)
    await router.push({ name: 'room', params: { code: roomCode } })
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Could not create the room.'
  } finally {
    busy.value = false
  }
}

async function join(): Promise<void> {
  if (!nameOk.value || !codeOk.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    const roomCode = await game.joinRoom(code.value, name.value)
    await router.push({ name: 'room', params: { code: roomCode } })
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Could not join the room.'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-8 px-5 py-10">
    <header class="text-center">
      <AppLogo size="lg" />
      <p class="mt-4 text-lg font-semibold text-ink-soft">One draws, everyone guesses — and the artist is the judge.</p>
    </header>

    <section class="card space-y-5 p-6">
      <div>
        <label class="label" for="nickname">Your nickname</label>
        <input
          id="nickname"
          v-model="name"
          class="input"
          :maxlength="MAX_NAME"
          placeholder="e.g. Picasso"
          autocomplete="nickname"
          @keydown.enter="create"
        />
      </div>

      <button class="btn-primary w-full text-lg" :disabled="!nameOk || busy" @click="create">🎨 Create room</button>

      <div class="flex items-center gap-3 text-xs font-extrabold tracking-wider text-ink-soft uppercase">
        <span class="h-0.5 flex-1 bg-ink/15" />or join a friend<span class="h-0.5 flex-1 bg-ink/15" />
      </div>

      <form class="flex gap-2" @submit.prevent="join">
        <input
          :value="code"
          class="input text-center font-mono tracking-[0.3em] uppercase"
          placeholder="CODE"
          aria-label="Room code or invite link"
          @input="onCodeInput"
        />
        <button type="submit" class="btn-secondary shrink-0" :disabled="!nameOk || !codeOk || busy">Join</button>
      </form>

      <p v-if="error" class="animate-pop-in rounded-xl border-2 border-coral bg-coral/10 px-3 py-2 text-sm font-bold text-coral" role="alert">
        {{ error }}
      </p>
    </section>

    <p class="text-center text-sm text-ink-soft">2–8 players · no sign-up · share the link and play</p>
  </main>
</template>
