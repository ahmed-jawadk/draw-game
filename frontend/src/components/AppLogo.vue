<script setup lang="ts">
defineProps<{ size?: 'sm' | 'lg' }>()
</script>

<template>
  <div class="inline-flex items-center gap-2 font-black tracking-tight" :class="size === 'lg' ? 'text-5xl sm:text-6xl' : 'text-2xl'">
    <span class="inline-block -rotate-6 rounded-xl border-2 border-ink bg-sun px-2 shadow-pop-sm" :class="size === 'lg' ? 'animate-float' : ''">✏️</span>
    <span>Let's <span class="text-coral">Draw</span></span>
  </div>
</template>
