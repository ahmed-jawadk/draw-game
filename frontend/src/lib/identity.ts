/**
 * Session credentials are kept in sessionStorage (per tab), so two windows of
 * the same browser are two different players, while a refresh resumes the
 * same seat. The nickname is remembered in localStorage for convenience.
 */

const NAME_KEY = 'letsdraw:name'
const sessionKey = (code: string): string => `letsdraw:session:${code.toUpperCase()}`

export interface Session {
  playerId: string
  token: string
}

export function loadName(): string {
  return localStorage.getItem(NAME_KEY) ?? ''
}

export function saveName(name: string): void {
  localStorage.setItem(NAME_KEY, name)
}

export function loadSession(code: string): Session | null {
  const raw = sessionStorage.getItem(sessionKey(code))
  if (!raw) return null
  try {
    const parsed: unknown = JSON.parse(raw)
    if (
      typeof parsed === 'object' &&
      parsed !== null &&
      typeof (parsed as Session).playerId === 'string' &&
      typeof (parsed as Session).token === 'string'
    ) {
      return parsed as Session
    }
  } catch {
    /* ignore */
  }
  return null
}

export function saveSession(code: string, session: Session): void {
  sessionStorage.setItem(sessionKey(code), JSON.stringify(session))
}

export function clearSession(code: string): void {
  sessionStorage.removeItem(sessionKey(code))
}

export function isRoomCode(value: string): boolean {
  return /^[A-Z0-9]{6}$/.test(value.toUpperCase())
}

export function inviteLink(code: string): string {
  return `${window.location.origin}/room/${code}`
}
