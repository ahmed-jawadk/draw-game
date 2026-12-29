import type { ClientMessage, ServerMessage } from '@/types/protocol'
import { isServerMessage } from '@/types/protocol'

export type SocketStatus = 'idle' | 'connecting' | 'open' | 'reconnecting' | 'closed'

type MessageHandler = (msg: ServerMessage) => void
type StatusHandler = (status: SocketStatus) => void

function defaultUrl(): string {
  const override = import.meta.env.VITE_WS_URL
  if (override) return override
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
  return `${proto}://${window.location.host}/ws/game/`
}

/**
 * Small WebSocket wrapper with exponential-backoff auto-reconnect and a
 * keep-alive ping. It knows nothing about the game: the store re-joins the
 * room itself whenever the status becomes `open` again.
 */
export class GameSocket {
  private ws: WebSocket | null = null
  private status: SocketStatus = 'idle'
  private attempts = 0
  private retryTimer: number | undefined
  private pingTimer: number | undefined
  private wanted = false
  private readonly messageHandlers = new Set<MessageHandler>()
  private readonly statusHandlers = new Set<StatusHandler>()

  constructor(private readonly url: string = defaultUrl()) {}

  get current(): SocketStatus {
    return this.status
  }

  onMessage(handler: MessageHandler): () => void {
    this.messageHandlers.add(handler)
    return () => this.messageHandlers.delete(handler)
  }

  onStatus(handler: StatusHandler): () => void {
    this.statusHandlers.add(handler)
    return () => this.statusHandlers.delete(handler)
  }

  connect(): void {
    this.wanted = true
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) return
    this.open()
  }

  /** Resolves once the socket is open (connecting if necessary). */
  ready(timeoutMs = 8000): Promise<void> {
    this.connect()
    if (this.status === 'open') return Promise.resolve()
    return new Promise((resolve, reject) => {
      const timer = window.setTimeout(() => {
        off()
        reject(new Error('Could not reach the game server.'))
      }, timeoutMs)
      const off = this.onStatus((s) => {
        if (s === 'open') {
          window.clearTimeout(timer)
          off()
          resolve()
        }
      })
    })
  }

  send(msg: ClientMessage): boolean {
    if (this.ws?.readyState !== WebSocket.OPEN) return false
    this.ws.send(JSON.stringify(msg))
    return true
  }

  close(): void {
    this.wanted = false
    window.clearTimeout(this.retryTimer)
    window.clearInterval(this.pingTimer)
    this.ws?.close(1000)
    this.ws = null
    this.setStatus('closed')
  }

  private open(): void {
    this.setStatus(this.attempts === 0 ? 'connecting' : 'reconnecting')
    const ws = new WebSocket(this.url)
    this.ws = ws

    ws.onopen = () => {
      this.attempts = 0
      this.setStatus('open')
      window.clearInterval(this.pingTimer)
      this.pingTimer = window.setInterval(() => this.send({ type: 'ping' }), 25_000)
    }
    ws.onmessage = (event: MessageEvent<string>) => {
      let data: unknown
      try {
        data = JSON.parse(event.data)
      } catch {
        return
      }
      if (!isServerMessage(data)) return
      for (const handler of this.messageHandlers) handler(data)
    }
    ws.onclose = () => {
      window.clearInterval(this.pingTimer)
      if (this.ws !== ws) return
      this.ws = null
      if (!this.wanted) {
        this.setStatus('closed')
        return
      }
      this.attempts += 1
      this.setStatus('reconnecting')
      const delay = Math.min(5000, 300 * 2 ** Math.min(this.attempts, 5)) + Math.random() * 250
      this.retryTimer = window.setTimeout(() => this.open(), delay)
    }
    ws.onerror = () => {
      // onclose follows and handles the retry.
    }
  }

  private setStatus(status: SocketStatus): void {
    if (this.status === status) return
    this.status = status
    for (const handler of this.statusHandlers) handler(status)
  }
}
