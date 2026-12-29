import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { GameSocket, type SocketStatus } from '@/lib/socket'
import { clearSession, loadName, loadSession, saveName, saveSession } from '@/lib/identity'
import type {
  ChatEntry,
  ClientMessage,
  GuessView,
  Phase,
  Point,
  PublicPlayer,
  RoomSnapshot,
  ServerMessage,
  Settings,
  StrokeData,
  Tool,
  TurnResult,
} from '@/types/protocol'

/** Canvas updates are pushed through this bus instead of reactive state. */
export type DrawEvent = { kind: 'append'; stroke: StrokeData; from: number } | { kind: 'reset' }

export interface Toast {
  id: number
  text: string
  tone: 'info' | 'error' | 'success'
}

const MAX_CHAT = 150
const JOIN_ERRORS = new Set(['room_not_found', 'room_full', 'server_full', 'invalid_name', 'too_long', 'invalid_text'])

export const useGameStore = defineStore('game', () => {
  const socket = new GameSocket()

  // ------------------------------------------------------------- state
  const status = ref<SocketStatus>('idle')
  const roomCode = ref<string | null>(null)
  const playerId = ref<string | null>(null)
  const myName = ref(loadName())

  const phase = ref<Phase>('lobby')
  const players = ref<PublicPlayer[]>([])
  const hostId = ref<string | null>(null)
  const settings = ref<Settings>({ rounds: 3, drawTime: 80 })
  const round = ref(0)
  const totalRounds = ref(3)
  const drawerId = ref<string | null>(null)
  const word = ref<string | null>(null)
  const mask = ref<string | null>(null)
  const wordLength = ref(0)
  const wordOptions = ref<string[] | null>(null)
  const deadline = ref<number | null>(null) // local epoch ms
  const phaseDuration = ref(0) // ms, for the timer ring
  const guesses = ref<GuessView[]>([])
  const chat = ref<ChatEntry[]>([])
  const lastTurn = ref<TurnResult | null>(null)
  const standings = ref<PublicPlayer[]>([])
  const toasts = ref<Toast[]>([])

  // Drawing data: intentionally not reactive (can be thousands of points).
  let strokes: StrokeData[] = []
  const drawListeners = new Set<(e: DrawEvent) => void>()

  // ------------------------------------------------------------- getters
  const me = computed(() => players.value.find((p) => p.id === playerId.value) ?? null)
  const isHost = computed(() => playerId.value !== null && playerId.value === hostId.value)
  const isDrawer = computed(
    () => playerId.value !== null && playerId.value === drawerId.value && ['choosing', 'drawing', 'reveal'].includes(phase.value),
  )
  const hasGuessed = computed(() => me.value?.hasGuessed ?? false)
  const drawer = computed(() => players.value.find((p) => p.id === drawerId.value) ?? null)
  const pendingCount = computed(() => guesses.value.filter((g) => g.status === 'pending').length)
  const inGame = computed(() => ['choosing', 'drawing', 'reveal'].includes(phase.value))
  const connected = computed(() => status.value === 'open')

  // ------------------------------------------------------------- helpers
  function emitDraw(e: DrawEvent): void {
    for (const fn of drawListeners) fn(e)
  }

  function onDraw(fn: (e: DrawEvent) => void): () => void {
    drawListeners.add(fn)
    return () => drawListeners.delete(fn)
  }

  function getStrokes(): readonly StrokeData[] {
    return strokes
  }

  function setDeadline(remainingMs: number | null, durationMs?: number): void {
    if (remainingMs === null) {
      deadline.value = null
      return
    }
    deadline.value = Date.now() + remainingMs
    phaseDuration.value = durationMs ?? remainingMs
  }

  let toastSeq = 0
  function toast(text: string, tone: Toast['tone'] = 'info'): void {
    const id = ++toastSeq
    toasts.value.push({ id, text, tone })
    window.setTimeout(() => {
      toasts.value = toasts.value.filter((t) => t.id !== id)
    }, 3500)
  }

  function pushChat(entry: ChatEntry): void {
    chat.value.push(entry)
    if (chat.value.length > MAX_CHAT) chat.value.splice(0, chat.value.length - MAX_CHAT)
  }

  function resetStrokes(next: StrokeData[] = []): void {
    strokes = next
    emitDraw({ kind: 'reset' })
  }

  function applySnapshot(s: RoomSnapshot): void {
    roomCode.value = s.code
    hostId.value = s.hostId
    phase.value = s.phase
    settings.value = s.settings
    round.value = s.round
    totalRounds.value = s.totalRounds
    drawerId.value = s.drawerId
    players.value = s.players
    word.value = s.word
    mask.value = s.mask
    wordLength.value = s.wordLength
    wordOptions.value = s.wordOptions
    guesses.value = s.guesses
    chat.value = s.chat
    lastTurn.value = s.lastTurn
    standings.value = s.phase === 'game_over' ? [...s.players].sort((a, b) => b.score - a.score) : []
    const duration = s.phase === 'drawing' ? s.drawTime * 1000 : s.phase === 'choosing' ? 10_000 : s.phase === 'reveal' ? 3000 : undefined
    setDeadline(s.remainingMs, duration)
    resetStrokes(s.strokes.map((st) => ({ ...st, points: [...st.points] })))
  }

  // ------------------------------------------------------------- inbound
  let pendingJoin: { resolve: (code: string) => void; reject: (err: Error) => void } | null = null

  function handle(msg: ServerMessage): void {
    switch (msg.type) {
      case 'joined':
        playerId.value = msg.playerId
        saveSession(msg.state.code, { playerId: msg.playerId, token: msg.token })
        applySnapshot(msg.state)
        pendingJoin?.resolve(msg.state.code)
        pendingJoin = null
        break
      case 'room_state':
        applySnapshot(msg.state)
        break
      case 'player_list':
        players.value = msg.players
        hostId.value = msg.hostId
        break
      case 'settings':
        settings.value = msg.settings
        totalRounds.value = msg.settings.rounds
        break
      case 'turn_choosing':
        phase.value = 'choosing'
        round.value = msg.round
        totalRounds.value = msg.totalRounds
        drawerId.value = msg.drawerId
        word.value = null
        mask.value = null
        wordLength.value = 0
        wordOptions.value = null
        guesses.value = []
        lastTurn.value = null
        setDeadline(msg.remainingMs)
        resetStrokes()
        break
      case 'word_options':
        wordOptions.value = msg.options
        setDeadline(msg.remainingMs)
        break
      case 'turn_start':
        phase.value = 'drawing'
        round.value = msg.round
        totalRounds.value = msg.totalRounds
        drawerId.value = msg.drawerId
        word.value = msg.word
        mask.value = msg.mask
        wordLength.value = msg.wordLength
        wordOptions.value = null
        setDeadline(msg.remainingMs, msg.drawTime * 1000)
        break
      case 'stroke': {
        let stroke = strokes[strokes.length - 1]
        let from = 0
        if (stroke && stroke.id === msg.strokeId) {
          from = stroke.points.length
          stroke.points.push(...msg.points)
        } else {
          stroke = { id: msg.strokeId, color: msg.color, size: msg.size, tool: msg.tool, points: [...msg.points] }
          strokes.push(stroke)
        }
        emitDraw({ kind: 'append', stroke, from })
        break
      }
      case 'undo':
        resetStrokes(strokes.filter((s) => s.id !== msg.strokeId))
        break
      case 'clear':
        resetStrokes()
        break
      case 'guess_received':
        if (!guesses.value.some((g) => g.id === msg.guess.id)) guesses.value.push(msg.guess)
        break
      case 'guess_marked': {
        const g = guesses.value.find((x) => x.id === msg.guessId)
        if (g) g.status = msg.status
        break
      }
      case 'player_guessed':
        pushChat(msg.entry)
        if (msg.playerId === playerId.value) toast('You guessed the word! 🎉', 'success')
        break
      case 'chat_wrong_guess':
      case 'chat_system':
        pushChat(msg.entry)
        break
      case 'turn_end':
        phase.value = 'reveal'
        lastTurn.value = msg.result
        word.value = msg.result.word
        players.value = msg.players
        wordOptions.value = null
        setDeadline(msg.remainingMs)
        break
      case 'game_over':
        phase.value = 'game_over'
        standings.value = msg.players
        drawerId.value = null
        setDeadline(null)
        break
      case 'error':
        if (pendingJoin && JOIN_ERRORS.has(msg.code)) {
          pendingJoin.reject(new Error(msg.message))
          pendingJoin = null
        } else if (msg.code === 'room_not_found' && roomCode.value) {
          // e.g. the server restarted while we were reconnecting: the room is gone.
          leaveRoom()
          toast('That room no longer exists.', 'error')
        } else {
          toast(msg.message, 'error')
        }
        break
      case 'pong':
        break
    }
  }

  socket.onMessage(handle)
  socket.onStatus((s) => {
    const wasReconnect = status.value === 'reconnecting'
    status.value = s
    // Transparent re-join after a dropped connection.
    if (s === 'open' && wasReconnect && roomCode.value && !pendingJoin) {
      const session = loadSession(roomCode.value)
      socket.send({ type: 'join', roomCode: roomCode.value, name: myName.value, ...(session ?? {}) })
    }
  })

  function waitForJoin(send: () => void): Promise<string> {
    pendingJoin?.reject(new Error('Cancelled'))
    return new Promise<string>((resolve, reject) => {
      const timer = window.setTimeout(() => {
        if (pendingJoin?.reject === wrappedReject) pendingJoin = null
        reject(new Error('The server did not answer.'))
      }, 8000)
      const wrappedReject = (err: Error): void => {
        window.clearTimeout(timer)
        reject(err)
      }
      pendingJoin = {
        resolve: (code) => {
          window.clearTimeout(timer)
          resolve(code)
        },
        reject: wrappedReject,
      }
      send()
    })
  }

  // ------------------------------------------------------------- actions
  function send(msg: ClientMessage): void {
    if (!socket.send(msg)) toast('Not connected — retrying…', 'error')
  }

  async function createRoom(name: string): Promise<string> {
    myName.value = name.trim()
    saveName(myName.value)
    await socket.ready()
    return waitForJoin(() => socket.send({ type: 'create_room', name: myName.value }))
  }

  async function joinRoom(code: string, name: string): Promise<string> {
    const upper = code.trim().toUpperCase()
    myName.value = name.trim()
    saveName(myName.value)
    await socket.ready()
    const session = loadSession(upper)
    return waitForJoin(() => socket.send({ type: 'join', roomCode: upper, name: myName.value, ...(session ?? {}) }))
  }

  function leaveRoom(): void {
    if (roomCode.value) {
      socket.send({ type: 'leave' })
      clearSession(roomCode.value)
    }
    roomCode.value = null
    playerId.value = null
    phase.value = 'lobby'
    players.value = []
    chat.value = []
    guesses.value = []
    resetStrokes()
  }

  // Lobby / game
  const updateSettings = (s: Settings): void => send({ type: 'update_settings', rounds: s.rounds, drawTime: s.drawTime })
  const startGame = (): void => send({ type: 'start_game' })
  const chooseWord = (index: number): void => send({ type: 'choose_word', index })
  const playAgain = (): void => send({ type: 'play_again' })
  const sendGuess = (text: string): void => send({ type: 'guess', text })
  const markGuess = (guessId: string, correct: boolean): void => send({ type: 'mark_guess', guessId, correct })
  const undo = (): void => send({ type: 'undo' })
  const clearCanvas = (): void => send({ type: 'clear' })

  // Drawing (drawer side): strokes are recorded locally, the server doesn't echo them back.
  function localStrokeStart(stroke: StrokeData): void {
    strokes.push(stroke)
  }

  function sendStrokeChunk(stroke: { id: string; color: string; size: number; tool: Tool }, points: Point[]): void {
    if (points.length === 0) return
    socket.send({ type: 'stroke', strokeId: stroke.id, color: stroke.color, size: stroke.size, tool: stroke.tool, points })
  }

  return {
    // state
    status, roomCode, playerId, myName, phase, players, hostId, settings, round, totalRounds,
    drawerId, word, mask, wordLength, wordOptions, deadline, phaseDuration, guesses, chat,
    lastTurn, standings, toasts,
    // getters
    me, isHost, isDrawer, hasGuessed, drawer, pendingCount, inGame, connected,
    // drawing bus
    onDraw, getStrokes, localStrokeStart, sendStrokeChunk,
    // actions
    createRoom, joinRoom, leaveRoom, updateSettings, startGame, chooseWord, playAgain,
    sendGuess, markGuess, undo, clearCanvas, toast,
  }
})
