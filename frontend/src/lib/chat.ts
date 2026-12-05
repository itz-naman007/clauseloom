/** Client for the contract assistant: POST a question, read the NDJSON stream the server sends back. */

export type ChatSource = { id: string; index: number; heading: string; excerpt: string };

/** The visitor's message allowance; `reset_in` is seconds until a cooldown ends (0 when none). */
export type ChatUsage = { limit: number; remaining: number; reset_in: number };

export type ChatErrorKind =
  | 'unconfigured'
  | 'auth'
  | 'rate_limit'
  | 'unavailable'
  | 'limit'
  | 'busy'
  | 'expired'
  | 'quota'
  | 'blocked'
  | 'network';

export type ChatEvent =
  | ({ type: 'usage' } & ChatUsage)
  | { type: 'sources'; sources: ChatSource[] }
  | { type: 'delta'; text: string }
  | { type: 'done' }
  | { type: 'error'; kind: ChatErrorKind; retry_after?: number | null; partial?: boolean; usage?: ChatUsage };

/** A request the server refused before streaming, or a connection that failed. */
export class ChatRequestError extends Error {
  constructor(
    public kind: ChatErrorKind,
    public usage?: ChatUsage,
  ) {
    super(kind);
  }
}

function isUsage(value: unknown): value is ChatUsage {
  const u = value as ChatUsage;
  return !!u && [u.limit, u.remaining, u.reset_in].every((n) => typeof n === 'number' && Number.isFinite(n));
}

function kindFor(status: number): ChatErrorKind {
  if (status === 429) return 'limit';
  if (status === 503) return 'unconfigured';
  if (status === 409) return 'busy';
  if (status === 404) return 'expired';
  return 'unavailable';
}

/** Splits a byte stream into parsed NDJSON events; tolerates chunks that end mid-line. */
export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<ChatEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let pending = '';
  try {
    for (;;) {
      const { value, done } = await reader.read();
      pending += decoder.decode(value, { stream: !done });
      const lines = pending.split('\n');
      pending = done ? '' : (lines.pop() ?? '');
      for (const line of lines) if (line.trim()) yield JSON.parse(line) as ChatEvent;
      if (done) return;
    }
  } finally {
    reader.releaseLock();
  }
}

export async function* askContract(
  session: string,
  question: string,
  lang: string,
  signal: AbortSignal,
): AsyncGenerator<ChatEvent> {
  let response: Response;
  try {
    response = await fetch(`/api/analyze/${session}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, lang }),
      signal,
    });
  } catch (error) {
    if (signal.aborted) throw error;
    throw new ChatRequestError('network');
  }
  if (!response.ok || !response.body) {
    if (response.status === 429) {
      const body = await response.json().catch(() => null);
      if (body?.code === 'chat_limit' && isUsage(body)) throw new ChatRequestError('quota', body);
    }
    throw new ChatRequestError(kindFor(response.status));
  }
  try {
    yield* readEvents(response.body);
  } catch (error) {
    if (signal.aborted) throw error;
    throw new ChatRequestError('network');
  }
}

/** The server's count of messages left for this visitor; null when it cannot be read. */
export async function fetchUsage(): Promise<ChatUsage | null> {
  try {
    const response = await fetch('/api/chat/usage');
    const body = response.ok ? await response.json() : null;
    return isUsage(body) ? body : null;
  } catch {
    return null;
  }
}

/** Clears the server-side conversation memory for a session ("New chat"). Failure only means older context stays. */
export function forgetChat(session: string) {
  return fetch(`/api/analyze/${session}/chat`, { method: 'DELETE' }).catch(() => undefined);
}

/** "4h 05m 12s" style countdown, with localized unit letters. */
export function countdown(ms: number, units: { h: string; m: string; s: string }) {
  const total = Math.max(0, Math.ceil(ms / 1000));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (n: number) => String(n).padStart(2, '0');
  if (h) return `${h}${units.h} ${pad(m)}${units.m} ${pad(s)}${units.s}`;
  if (m) return `${m}${units.m} ${pad(s)}${units.s}`;
  return `${s}${units.s}`;
}
