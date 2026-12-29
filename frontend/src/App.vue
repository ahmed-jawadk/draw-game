<script setup lang="ts">
import { RouterView } from 'vue-router'
import ToastStack from '@/components/ToastStack.vue'
import { useGameStore } from '@/stores/game'

const game = useGameStore()
</script>

<template>
  <div class="min-h-dvh">
    <Transition name="fade">
      <div
        v-if="game.roomCode && game.status === 'reconnecting'"
        class="fixed inset-x-0 top-0 z-50 bg-sun pt-[calc(0.375rem+env(safe-area-inset-top,0px))] pb-1.5 text-center text-sm font-bold text-ink shadow-pop-sm"
        role="status"
      >
        Connection lost, reconnecting…
      </div>
    </Transition>
    <RouterView />
    <ToastStack />
  </div>
</template>

<style>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 200ms ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
