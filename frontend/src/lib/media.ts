import { onBeforeUnmount, ref, type Ref } from 'vue'

/** Reactive `matchMedia`. Use for layout decisions that need different markup, not just styles. */
export function useMediaQuery(query: string): Ref<boolean> {
  const mql = window.matchMedia(query)
  const matches = ref(mql.matches)
  const update = (e: MediaQueryListEvent): void => {
    matches.value = e.matches
  }
  mql.addEventListener('change', update)
  onBeforeUnmount(() => mql.removeEventListener('change', update))
  return matches
}

/** Phone held sideways: wide but very short. Must match `landscape-phone` in style.css. */
export const LANDSCAPE_PHONE = '(orientation: landscape) and (max-height: 500px)'
