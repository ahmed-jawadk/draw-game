# ✏️ Let's Draw

A real-time multiplayer drawing & guessing game. One player draws, the others type guesses — and **the drawer judges every guess by hand** with ✓ / ✗.

- **Frontend:** Vue 3 + TypeScript (strict) + Vite + Tailwind CSS v4, Pinia, Vue Router, native Canvas + Pointer Events
- **Backend:** Django + Django Channels on Daphne, Redis channel layer (in-memory fallback), no database, no accounts

```
.
├── backend/              Django + Channels
│   ├── config/           settings, ASGI routing, /api/health
│   ├── game/
│   │   ├── logic.py      ← pure, synchronous game rules (all visibility decisions live here)
│   │   ├── rooms.py      ← async runtime: room registry, delivery, server-side timers, reconnect grace
│   │   ├── consumers.py  ← thin WebSocket adapter (size limit, rate limit, JSON parsing)
│   │   └── words.json    ← word list (280 words, edit freely)
│   └── tests/            pytest: rules + end-to-end WebSocket tests
├── frontend/             Vue 3 app (+ Dockerfile and Caddyfile for production)
│   └── src/
│       ├── types/protocol.ts   ← typed WebSocket protocol (shared message types)
│       ├── lib/socket.ts       ← WebSocket wrapper with auto-reconnect
│       ├── stores/game.ts      ← Pinia store: applies server messages, exposes actions
│       └── components/         DrawingCanvas, Toolbar, GuessPanel, GuessCard, ChatInput, PlayerList, Timer, Lobby, Scoreboard, …
├── docker-compose.yml        Redis for local development
├── docker-compose.prod.yml   production stack: Caddy + Daphne + Redis
└── .env.production.example   production settings template
```

---

## Running locally

**Requirements:** Python 3.11+ · Node 20+ · (optional) Docker for Redis.

### 1. Redis (optional but recommended)

```bash
docker compose up -d redis
```

No Docker? Leave `REDIS_URL` empty in `backend/.env` and the backend uses Channels' in-memory layer instead. Since all game state lives in one process anyway, this works fine for local play.

### 2. Backend (terminal 1)

```bash
cd backend
python -m venv .venv
# Windows:  .venv\Scripts\activate        macOS/Linux:  source .venv/bin/activate
pip install -r requirements-dev.txt   # runtime deps + pytest/ruff/mypy
cp .env.example .env        # Windows PowerShell: Copy-Item .env.example .env
daphne -b 0.0.0.0 -p 8000 config.asgi:application
```

Check it: <http://localhost:8000/api/health> → `{"status": "ok", "rooms": 0}`

### 3. Frontend (terminal 2)

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The Vite dev server proxies `/ws` and `/api` to Daphne on port 8000, so the browser only ever talks to one origin.

### 4. Test with two browser windows

Each **tab** gets its own player identity (stored in `sessionStorage`), so any two separate windows/tabs work:

1. **Window A** → <http://localhost:5173> → type a nickname → **Create room**.
2. In the lobby click **Copy invite link**.
3. **Window B** (a new window, or an incognito window) → paste the link → enter a different nickname → **Join game**.
4. In window A (the host) pick rounds / draw time and press **Start game**.
5. The drawer picks one of three words (10 s, auto-picked otherwise) and draws. The other window sees it live.
6. The guesser types guesses. They show up as **pending…** for the guesser and as cards with ✓ / ✗ for the drawer (an exact match glows green).
   - ✗ → the guess appears in everyone's chat.
   - ✓ → everyone sees "*name* guessed the word!", never the text.
7. After everyone guesses or time runs out, the word is revealed for 3 s and the next player draws.
8. After the last round: podium + **Play again** (host).

Things worth trying: refresh a tab mid-turn (you keep your seat and the drawing is replayed), resize a window (the drawing rescales), close the drawer's tab (after a 10 s grace the turn ends and the game moves on), close the host's tab (another player becomes host).

**Mobile:** touch drawing, landscape (canvas left, tools right), notch/safe-area padding, no pull-to-refresh or swipe-back while playing (the browser back button asks before leaving a game). Tested in Chromium and WebKit (Safari engine) at 320–820 px widths, portrait and landscape.

**Playing from a phone on the same Wi-Fi:** set `DJANGO_ALLOWED_HOSTS=*` in `backend/.env`, restart Daphne, then open `http://<your-computer-LAN-IP>:5173` on the phone.

### Tests & checks

```bash
cd backend
python -m pytest                                        # 51 tests: rules, scoring, visibility, secrecy, timers, disconnects, room cap, e2e WebSocket
ruff check . && ruff format --check .                  # lint + formatting
mypy game config --ignore-missing-imports --strict      # static types

cd frontend
npm run typecheck                                       # vue-tsc -b: strict TS + strict template checking
npm run build                                           # type-check + production build
```

The same checks run on every push via GitHub Actions (`.github/workflows/ci.yml`).

---

## Deploying to a server

The production stack is three containers, started with one command:

```
Internet ──HTTPS──▶ web (Caddy: static files, TLS, security headers)
                      ├── /ws/*, /api/*  ──▶ backend (Daphne, 1 process) ──▶ redis (channel layer)
                      └── everything else ──▶ built Vue app (SPA fallback for /room/CODE links)
```

**You need:** a Linux server (any small VPS, 1 GB RAM is plenty) with Docker + Docker Compose, a domain name whose DNS **A record** points at the server, and ports **80 and 443** open.

```bash
git clone <your-repo-url> lets-draw && cd lets-draw
cp .env.production.example .env
nano .env        # set SITE_ADDRESS, DJANGO_ALLOWED_HOSTS and DJANGO_SECRET_KEY (see comments in the file)
docker compose -f docker-compose.prod.yml up -d --build
```

Open `https://<your-domain>`. Caddy obtains and renews the Let's Encrypt certificate automatically; the first request can take a few seconds while it does.

| Task | Command |
|---|---|
| Logs | `docker compose -f docker-compose.prod.yml logs -f` |
| Update after `git pull` | `docker compose -f docker-compose.prod.yml up -d --build` |
| Health | `curl https://<your-domain>/api/health` |
| Stop | `docker compose -f docker-compose.prod.yml down` |

**Production behaviour**

- `DJANGO_DEBUG` is forced to `false`; the backend refuses to start without a real `DJANGO_SECRET_KEY`.
- Caddy redirects HTTP → HTTPS and sends HSTS, a strict Content-Security-Policy, `X-Frame-Options`, `nosniff`, `Referrer-Policy` and `Permissions-Policy`. Hashed assets are cached for a year, `index.html` is never cached, so deploys show up immediately.
- WebSockets only accept connections whose `Origin` is in `DJANGO_ALLOWED_HOSTS`; unknown `Host` headers get 400.
- `MAX_ROOMS` (default 500) caps memory use; past it, *Create room* shows "server is full".
- **Run exactly one backend container.** Game state lives in that process's memory, so a restart or redeploy ends games in progress (players see "That room no longer exists" and land on the home page). Deploy when nobody is playing, or accept that.
- CI (`.github/workflows/ci.yml`) builds these images and smoke-tests the whole stack through Caddy on every push, so a broken Dockerfile or Caddyfile is caught before you deploy.

**Not using Docker?** Run `daphne -b 127.0.0.1 -p 8000 --proxy-headers config.asgi:application` under systemd with the same environment variables (plus `REDIS_URL`), serve `frontend/dist` with any web server, and proxy `/ws/` (with WebSocket upgrade) and `/api/` to port 8000. `frontend/Caddyfile` shows every header and rule needed.

---

## Game rules (as implemented)

| | |
|---|---|
| Players | 2–8 per room; late joiners are added to the current round's drawing queue |
| Settings | rounds 1–5 (default 3), draw time 30–120 s (default 80), host only, lobby only |
| Turn | choose word (10 s) → draw (draw time) → reveal (3 s) |
| Turn ends | all guessers marked ✓, time is up, or the drawer leaves |
| Rotation | every player draws once per round, in join order |
| Guesser points | `50 + 250 × (time remaining when the guess was SENT / draw time)` — slow judging never costs points |
| First-guess bonus | +50 to the **earliest-sent** correct guess (moves if the drawer marks an earlier one later) |
| Drawer points | +50 per correct guesser |
| Unmarked guesses | auto-marked ✗ at the end of the turn (and published like any ✗) |

### Security / anti-cheat

- The secret word and the three options are only ever addressed to the drawer. Guessers get a mask (`_ _ _ _`) and a letter count until `turn_end`. The *exact-match* hint is also drawer-only, since it is derived from the word.
- A ✗ on a guess that contains the word is published as "(hidden guess)", so a mis-click can't leak it.
- Every rule is enforced server-side in `game/logic.py`: only the current drawer may draw / undo / clear / mark; each guess can be marked once and only during its own turn; guesses from the drawer or from players already marked correct are ignored; all timers run on the server.
- Limits: nickname ≤ 20 chars, guess ≤ 60 chars, guesses ≥ 0.5 s apart and ≤ 5 per 5 s, messages ≤ 64 KB, per-connection token-bucket rate limit, stroke coordinates clamped to 0–1, brush size and colour validated, per-turn stroke/point caps.
- Reconnect uses a random per-player token. A wrong token gets a fresh identity rather than taking over a seat.
- WebSocket connections are checked against `DJANGO_ALLOWED_HOSTS` (Origin header).
- With `DJANGO_DEBUG=false` the backend refuses to start unless `DJANGO_SECRET_KEY` is set to a real value.

### Design notes

- **Testable core.** `Room` in `logic.py` is a plain state machine: every method takes `now` and returns a list of `Out(to=[player ids], msg)`. Because visibility is decided there, tests can assert exactly who receives what.
- **Ordering.** Each room action runs under an `asyncio.Lock` together with delivery of its messages, so all clients see events in the same order.
- **Disconnects.** A dropped player is marked offline and kept for a 10 s grace period (refresh-safe), then removed: the turn ends if they were drawing, the host is reassigned if needed, and empty rooms are deleted.
- **Single process.** Game state is in memory, so run **one** Daphne process. Redis is the channel layer (message transport). Scaling out would mean moving `Room` state into Redis.

### Adding words

Edit `backend/game/words.json` (`{"words": [...]}`; lower-case, spaces/hyphens OK), or point `WORDS_FILE` in `.env` at your own file. Restart Daphne.

---

## WebSocket protocol

Endpoint: `ws://<host>/ws/game/`. All frames are JSON objects with a `type`. The full typed definitions live in [`frontend/src/types/protocol.ts`](frontend/src/types/protocol.ts).
Coordinates are **normalized** (`0..1` of the canvas width/height; canvas is always 4:3). Brush `size` is a fraction of the canvas width.

### Client → server

| type | payload | who |
|---|---|---|
| `create_room` | `name` | anyone |
| `join` | `roomCode, name, playerId?, token?` (id + token resume a seat) | anyone |
| `leave` | – | member |
| `update_settings` | `rounds, drawTime` | host, lobby |
| `start_game` | – | host, lobby, ≥ 2 players |
| `choose_word` | `index` (0–2) | drawer, choosing |
| `stroke` | `strokeId, color, size, tool ('pen'\|'eraser'), points: [x,y][]` — sent in batches every ~40 ms; same `strokeId` = continue the stroke | drawer, drawing |
| `undo` / `clear` | – | drawer, drawing |
| `guess` | `text` | guesser, drawing |
| `mark_guess` | `guessId, correct: boolean` | drawer, drawing |
| `play_again` | – | host, game over |
| `ping` | – | anyone (→ `pong`) |

### Server → client

| type | payload | sent to |
|---|---|---|
| `joined` | `playerId, token, state: RoomSnapshot` | the joining player |
| `room_state` | `state: RoomSnapshot` (after *play again*) | each player |
| `player_list` | `players: PublicPlayer[], hostId` | everyone |
| `settings` | `settings: {rounds, drawTime}` | everyone |
| `turn_choosing` | `round, totalRounds, drawerId, remainingMs` | everyone |
| `word_options` | `options: string[3], remainingMs` | **drawer only** |
| `turn_start` | `round, totalRounds, drawerId, word, mask, wordLength, remainingMs, drawTime` — `word` is `null` for guessers | everyone |
| `stroke` | same fields as the client message | everyone except the drawer |
| `undo` | `strokeId` | everyone |
| `clear` | – | everyone |
| `guess_received` | `guess: {id, playerId, playerName, text, status, isMatch?}` — `isMatch` drawer-only | **drawer + that guesser** |
| `guess_marked` | `guessId, status` | **drawer + that guesser** |
| `player_guessed` | `playerId, name, entry` (no guess text) | everyone |
| `chat_wrong_guess` | `entry: {id, kind, playerId, name, text}` | everyone |
| `chat_system` | `entry` (joins, leaves, host changes) | everyone |
| `turn_end` | `result: {word, reason, drawerId, pointsGained}, remainingMs, players` | everyone |
| `game_over` | `players` (sorted by score) | everyone |
| `error` | `code, message` | the sender |

`RoomSnapshot` (sent on join/reconnect) contains only what that player may see: phase, settings, round, players, the word (drawer or reveal only), mask, word options (drawer only), remaining time, the current turn's **full stroke history** (so the drawing is replayed), the guesses visible to that player, chat, and the last turn result.

Timers: the server sends `remainingMs` and the client counts down locally from it, so clock differences between machines don't matter.
