/**
 * Let's Draw WebSocket protocol.
 *
 * Every frame is a JSON object with a `type` discriminator. The server is
 * authoritative: it validates every client message and decides who receives
 * each server message (see backend/game/logic.py).
 */

export type Phase = 'lobby' | 'choosing' | 'drawing' | 'reveal' | 'game_over'
export type GuessStatus = 'pending' | 'correct' | 'wrong'
export type Tool = 'pen' | 'eraser'
export type TurnEndReason = 'time_up' | 'all_guessed' | 'drawer_left'
export type ChatKind = 'wrong_guess' | 'correct' | 'system'

/** Normalized canvas coordinate: [x, y], both in 0..1. */
export type Point = [number, number]

export interface Settings {
  rounds: number
  drawTime: number
}

export interface PublicPlayer {
  id: string
  name: string
  score: number
  connected: boolean
  isHost: boolean
  isDrawer: boolean
  hasGuessed: boolean
}

export interface StrokeData {
  id: string
  color: string
  /** Brush width as a fraction of the canvas width. */
  size: number
  tool: Tool
  points: Point[]
}

export interface GuessView {
  id: string
  playerId: string
  playerName: string
  text: string
  status: GuessStatus
  /** Only present for the drawer: the guess exactly matches the word. */
  isMatch?: boolean
}

export interface ChatEntry {
  id: string
  kind: ChatKind
  playerId: string | null
  name: string
  text: string
}

export interface TurnResult {
  word: string | null
  reason: TurnEndReason
  drawerId: string | null
  pointsGained: Record<string, number>
}

/** Everything a player may know about the room (sent on join / reconnect). */
export interface RoomSnapshot {
  code: string
  hostId: string | null
  phase: Phase
  settings: Settings
  round: number
  totalRounds: number
  drawerId: string | null
  players: PublicPlayer[]
  /** Only for the drawer while drawing, or for everyone during the reveal. */
  word: string | null
  mask: string | null
  wordLength: number
  wordOptions: string[] | null
  remainingMs: number | null
  drawTime: number
  strokes: StrokeData[]
  guesses: GuessView[]
  chat: ChatEntry[]
  lastTurn: TurnResult | null
}

// ---------------------------------------------------------------- client → server

export type ClientMessage =
  | { type: 'create_room'; name: string }
  | { type: 'join'; roomCode: string; name: string; playerId?: string; token?: string }
  | { type: 'leave' }
  | { type: 'update_settings'; rounds: number; drawTime: number }
  | { type: 'start_game' }
  | { type: 'choose_word'; index: number }
  | { type: 'stroke'; strokeId: string; color: string; size: number; tool: Tool; points: Point[] }
  | { type: 'undo' }
  | { type: 'clear' }
  | { type: 'guess'; text: string }
  | { type: 'mark_guess'; guessId: string; correct: boolean }
  | { type: 'play_again' }
  | { type: 'ping' }

// ---------------------------------------------------------------- server → client

export type ServerMessage =
  | { type: 'joined'; playerId: string; token: string; state: RoomSnapshot }
  | { type: 'room_state'; state: RoomSnapshot }
  | { type: 'player_list'; players: PublicPlayer[]; hostId: string | null }
  | { type: 'settings'; settings: Settings }
  | { type: 'turn_choosing'; round: number; totalRounds: number; drawerId: string; remainingMs: number }
  | { type: 'word_options'; options: string[]; remainingMs: number }
  | {
      type: 'turn_start'
      round: number
      totalRounds: number
      drawerId: string
      word: string | null
      mask: string
      wordLength: number
      remainingMs: number
      drawTime: number
    }
  | { type: 'stroke'; strokeId: string; color: string; size: number; tool: Tool; points: Point[] }
  | { type: 'undo'; strokeId: string }
  | { type: 'clear' }
  | { type: 'guess_received'; guess: GuessView }
  | { type: 'guess_marked'; guessId: string; status: 'correct' | 'wrong' }
  | { type: 'player_guessed'; playerId: string; name: string; entry: ChatEntry }
  | { type: 'chat_wrong_guess'; entry: ChatEntry }
  | { type: 'chat_system'; entry: ChatEntry }
  | { type: 'turn_end'; result: TurnResult; remainingMs: number; players: PublicPlayer[] }
  | { type: 'game_over'; players: PublicPlayer[] }
  | { type: 'error'; code: string; message: string }
  | { type: 'pong' }

export type ServerMessageType = ServerMessage['type']

export function isServerMessage(value: unknown): value is ServerMessage {
  return (
    typeof value === 'object' &&
    value !== null &&
    'type' in value &&
    typeof (value as { type: unknown }).type === 'string'
  )
}
