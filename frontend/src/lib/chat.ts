/** Client for the contract assistant: POST a question, read the NDJSON stream the server sends back. */

export type ChatSource = { id: string; index: number; heading: string; excerpt: string };

export type ChatErrorKind =
  | 'unconfigured'
  | 'auth'
  | 'rate_limit'
  | 'unavailable'
  | 'limit'
  | 'busy'
  | 'expired'
  | 'network';

export type ChatEvent =
  | { type: 'sources'; sources: ChatSource[] }
  | { type: 'delta'; text: string }
  | { type: 'done' }
  | { type: 'error'; kind: ChatErrorKind; retry_after?: number | null; partial?: boolean };

/** A request the server refused before streaming, or a connection that failed. */
export class ChatRequestError extends Error {
  constructor(public kind: ChatErrorKind) {
    super(kind);
  }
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
    throw new ChatRequestError(kindFor(response.status));
  }
  try {
    yield* readEvents(response.body);
  } catch (error) {
    if (signal.aborted) throw error;
    throw new ChatRequestError('network');
  }
}

/** Clears the server-side conversation memory for a session ("New chat"). Failure only means older context stays. */
export function forgetChat(session: string) {
  return fetch(`/api/analyze/${session}/chat`, { method: 'DELETE' }).catch(() => undefined);
}
