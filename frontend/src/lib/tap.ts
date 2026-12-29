import type { Directive } from 'vue'

/**
 * `v-tap="handler"` — activate a button on a clean pointer release instead of `click`.
 *
 * Why: on touch devices the browser only synthesizes `click` when its gesture
 * recognizer classifies the touch as a tap. Right after a drag (i.e. right after
 * the drawer finishes a stroke) that classification can fail and the first tap
 * on Undo / ✓ / ✗ is silently dropped. Pointer events always arrive, so we use
 * them directly:
 *   - fires on `pointerup` when the same pointer went down on this element and
 *     moved less than MOVE_TOLERANCE px (dragging off cancels, like native);
 *   - keyboard activation (Enter / Space → `click` with `detail === 0`) still works;
 *   - a `click` that follows a handled pointer release is ignored (no double fire).
 */

const MOVE_TOLERANCE = 12

type Handler = () => void

interface TapState {
  handler: Handler
  down: { id: number; x: number; y: number } | null
  cleanup: () => void
}

const states = new WeakMap<HTMLElement, TapState>()

function isDisabled(el: HTMLElement): boolean {
  return (el as HTMLButtonElement).disabled === true || el.getAttribute('aria-disabled') === 'true'
}

export const vTap: Directive<HTMLElement, Handler> = {
  mounted(el, binding) {
    const state: TapState = { handler: binding.value, down: null, cleanup: () => {} }

    const onDown = (e: PointerEvent): void => {
      if (e.pointerType === 'mouse' && e.button !== 0) return
      state.down = { id: e.pointerId, x: e.clientX, y: e.clientY }
    }
    const onUp = (e: PointerEvent): void => {
      const down = state.down
      state.down = null
      if (!down || down.id !== e.pointerId || isDisabled(el)) return
      if (Math.hypot(e.clientX - down.x, e.clientY - down.y) > MOVE_TOLERANCE) return
      state.handler()
    }
    const onCancel = (): void => {
      state.down = null
    }
    const onClick = (e: MouseEvent): void => {
      // Pointer-initiated clicks were already handled on pointerup.
      if (e.detail === 0 && !isDisabled(el)) state.handler()
    }

    el.addEventListener('pointerdown', onDown)
    el.addEventListener('pointerup', onUp)
    el.addEventListener('pointercancel', onCancel)
    el.addEventListener('click', onClick)
    state.cleanup = () => {
      el.removeEventListener('pointerdown', onDown)
      el.removeEventListener('pointerup', onUp)
      el.removeEventListener('pointercancel', onCancel)
      el.removeEventListener('click', onClick)
    }
    states.set(el, state)
  },
  updated(el, binding) {
    const state = states.get(el)
    if (state) state.handler = binding.value
  },
  beforeUnmount(el) {
    states.get(el)?.cleanup()
    states.delete(el)
  },
}
