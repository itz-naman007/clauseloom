import {
  Fragment,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type ReactNode,
} from 'react';
import { ArrowUp, Clock, FileText, MessageSquareText, RotateCcw, Sparkles, Square, X } from 'lucide-react';
import type { Dict } from '../../lib/i18n';
import {
  askContract,
  ChatRequestError,
  countdown,
  fetchUsage,
  forgetChat,
  type ChatErrorKind,
  type ChatSource,
  type ChatUsage,
} from '../../lib/chat';
import { fmt, type ClauseResult } from '../../lib/types';

type Message = {
  id: number;
  role: 'user' | 'assistant';
  text: string;
  sources?: ChatSource[];
  state?: 'streaming' | 'done' | 'error' | 'stopped';
  error?: string;
  question?: string;
};

type Props = {
  t: Dict;
  session: string;
  done: boolean;
  lang: string;
  docType?: string;
  available: boolean;
  providerName: string;
  clauses: ClauseResult[];
  onJump: (id: string) => void;
};

const MOBILE = '(max-width: 700px)';

/** Allowance as the panel tracks it: `resetAt` is a local timestamp for the countdown (the server enforces it). */
type Quota = { limit: number; remaining: number; resetAt: number };

function toQuota(usage: ChatUsage): Quota {
  return {
    limit: usage.limit,
    remaining: usage.remaining,
    resetAt: usage.reset_in ? Date.now() + usage.reset_in * 1000 : 0,
  };
}

/** Floating contract assistant: a launcher button and a chat drawer that streams answers about this contract. */
export default function ChatPanel({
  t,
  session,
  done,
  lang,
  docType,
  available,
  providerName,
  clauses,
  onJump,
}: Props) {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [quota, setQuota] = useState<Quota | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const controller = useRef<AbortController | null>(null);
  const nextId = useRef(1);
  const log = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const launcher = useRef<HTMLButtonElement>(null);
  const ids = useMemo(() => new Map(clauses.map((c) => [c.clause.index, c.clause.id])), [clauses]);

  const cooling = !!quota && quota.remaining <= 0 && quota.resetAt > now;
  const ready = done && available && !cooling;
  const suggestions = [
    t.chatSuggestRisk,
    docType === 'rental' ? t.chatSuggestRental : docType === 'freelance' ? t.chatSuggestFreelance : t.chatSuggestOther,
    t.chatSuggestExit,
  ];

  useEffect(() => () => controller.current?.abort(), []);

  // The server's count, read when the panel appears (so a refresh or a new review shows the real allowance).
  useEffect(() => {
    let live = true;
    void fetchUsage().then((usage) => live && usage && setQuota(toQuota(usage)));
    return () => {
      live = false;
    };
  }, []);

  // Live countdown during a cooldown; when it ends, ask the server rather than assuming access is back.
  const resetAt = quota?.remaining === 0 ? quota.resetAt : 0;
  useEffect(() => {
    if (!resetAt) return;
    const timer = setInterval(() => {
      const current = Date.now();
      setNow(current);
      if (current >= resetAt) {
        clearInterval(timer);
        void fetchUsage().then((usage) => usage && setQuota(toQuota(usage)));
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [resetAt]);

  useEffect(() => {
    if (!open) return;
    field.current?.focus();
    const close = (e: globalThis.KeyboardEvent) => e.key === 'Escape' && hide();
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [open]);

  // Follow the answer as it streams, unless the reader has scrolled up to read earlier messages.
  useEffect(() => {
    const el = log.current;
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 160) el.scrollTop = el.scrollHeight;
  }, [messages]);

  // The launcher is invisible while the panel is open, so focus returns to it after the panel has closed.
  const wasOpen = useRef(false);
  useEffect(() => {
    if (wasOpen.current && !open) launcher.current?.focus();
    wasOpen.current = open;
  }, [open]);

  function hide() {
    setOpen(false);
  }

  function update(id: number, change: (m: Message) => Partial<Message>) {
    setMessages((list) => list.map((m) => (m.id === id ? { ...m, ...change(m) } : m)));
  }

  function errorText(kind: ChatErrorKind, retry?: number | null) {
    switch (kind) {
      case 'rate_limit':
        return retry && retry > 0 ? fmt(t.chatRateLimit, { n: retry }) : t.chatRateLimitShort;
      case 'limit':
        return t.chatLimit;
      case 'auth':
        return t.chatAuth;
      case 'unconfigured':
        return t.chatUnavailable;
      case 'busy':
        return t.chatBusy;
      case 'expired':
        return t.chatExpired;
      case 'quota':
        return t.chatLimitReached;
      case 'blocked':
        return t.chatBlocked;
      default:
        return t.chatFailed;
    }
  }

  async function send(question: string) {
    question = question.trim();
    if (!question || sending || !ready) return;
    const ask = nextId.current++;
    const answer = nextId.current++;
    setMessages((list) => [
      ...list,
      { id: ask, role: 'user', text: question },
      { id: answer, role: 'assistant', text: '', state: 'streaming', question },
    ]);
    setInput('');
    setSending(true);
    const abort = new AbortController();
    controller.current = abort;
    try {
      for await (const event of askContract(session, question, lang, abort.signal)) {
        if (event.type === 'usage') setQuota(toQuota(event));
        else if (event.type === 'sources') update(answer, () => ({ sources: event.sources }));
        else if (event.type === 'delta') update(answer, (m) => ({ text: m.text + event.text }));
        else if (event.type === 'done') update(answer, () => ({ state: 'done' }));
        else if (event.type === 'error') {
          if (event.usage) setQuota(toQuota(event.usage));
          update(answer, () => ({
            state: 'error',
            // A withheld answer is removed entirely, not left half-shown.
            ...(event.kind === 'blocked' ? { text: '', sources: [] } : {}),
            error:
              event.partial && event.kind !== 'blocked'
                ? `${t.chatPartial} ${errorText(event.kind, event.retry_after)}`
                : errorText(event.kind, event.retry_after),
          }));
        }
      }
      // A stream that closes without "done" or "error" was cut by the network.
      update(answer, (m) => (m.state === 'streaming' ? { state: 'error', error: t.chatFailed } : {}));
    } catch (error) {
      if (abort.signal.aborted) update(answer, () => ({ state: 'stopped' }));
      else {
        const known = error instanceof ChatRequestError;
        if (known && error.usage) setQuota(toQuota(error.usage));
        update(answer, () => ({
          state: 'error',
          error: known ? errorText(error.kind) : t.chatFailed,
        }));
      }
    } finally {
      if (controller.current === abort) controller.current = null;
      setSending(false);
      field.current?.focus();
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (sending) controller.current?.abort();
    else void send(input);
  }

  function keys(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send(input);
    }
  }

  function reset() {
    controller.current?.abort();
    setMessages([]);
    void forgetChat(session);
    field.current?.focus();
  }

  function jump(id: string) {
    if (window.matchMedia(MOBILE).matches) setOpen(false);
    onJump(id);
  }

  // Turns "Clause 3" / "शर्त 3" in an answer into a button that opens that clause in the review.
  function clauseLink(label: string, n: number, key: string) {
    const id = ids.get(n);
    if (!id) return label;
    return (
      <button
        key={key}
        type="button"
        className="chat-cite"
        onClick={() => jump(id)}
        aria-label={fmt(t.chatOpenClause, { n })}
      >
        {label}
      </button>
    );
  }

  const status = !available
    ? t.chatUnavailable
    : !done
      ? t.chatWaitAnalysis
      : fmt(t.chatPrivacy, { provider: providerName });

  return (
    <>
      <button
        ref={launcher}
        type="button"
        className={`chat-launcher ${open ? 'hidden' : ''}`}
        onClick={() => setOpen(true)}
        aria-expanded={open}
        aria-controls="chat-panel"
      >
        <span className="chat-launcher-icon">
          <MessageSquareText size={18} />
        </span>
        <span>{t.chatOpen}</span>
      </button>

      <aside id="chat-panel" className={`chat-panel ${open ? 'open' : ''}`} aria-labelledby="chat-title" hidden={!open}>
        <header className="chat-head">
          <span className="icon-tile">
            <Sparkles size={18} />
          </span>
          <div>
            <h2 id="chat-title">{t.chatTitle}</h2>
            <p>{t.chatSubtitle}</p>
          </div>
          <div className="chat-head-actions">
            {messages.length > 0 && (
              <button type="button" onClick={reset} aria-label={t.chatClear} title={t.chatClear}>
                <RotateCcw size={16} />
              </button>
            )}
            <button type="button" onClick={hide} aria-label={t.chatClose} title={t.chatClose}>
              <X size={18} />
            </button>
          </div>
        </header>

        <div className="chat-log" ref={log}>
          {messages.length === 0 ? (
            <div className="chat-welcome">
              <div className="chat-welcome-mark" aria-hidden="true">
                <Sparkles size={22} />
              </div>
              <h3>
                {t.chatWelcomeTitle} <span className="gradient-text">{t.chatWelcomeAccent}</span>
              </h3>
              <p>{t.chatWelcomeText}</p>
              <div className="chat-suggestions">
                {suggestions.map((s) => (
                  <button key={s} type="button" onClick={() => void send(s)} disabled={!ready}>
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div role="log" aria-live="polite" aria-label={t.chatTitle} className="chat-messages">
              {messages.map((m) => (
                <article key={m.id} className={`chat-msg ${m.role}`} data-state={m.state}>
                  {m.role === 'assistant' && (
                    <span className="chat-avatar" aria-hidden="true">
                      <Sparkles size={14} />
                    </span>
                  )}
                  <div className="chat-bubble">
                    <span className="sr-only">{m.role === 'user' ? t.chatYou : t.chatAssistant}: </span>
                    {m.role === 'user' ? (
                      <p>{m.text}</p>
                    ) : m.text ? (
                      <Rich text={m.text} link={clauseLink} />
                    ) : m.state === 'streaming' ? (
                      <p className="chat-thinking">
                        <span className="chat-dots" aria-hidden="true">
                          <i />
                          <i />
                          <i />
                        </span>
                        {t.chatThinking}
                      </p>
                    ) : null}
                    {m.state === 'streaming' && m.text && <span className="chat-caret" aria-hidden="true" />}
                    {m.state === 'stopped' && <p className="chat-note">{t.chatStopped}</p>}
                    {m.state === 'error' && (
                      <p className="chat-error" role="alert">
                        {m.error}
                        {m.question && !cooling && (
                          <button
                            type="button"
                            className="text-link"
                            onClick={() => void send(m.question!)}
                            disabled={sending}
                          >
                            {t.chatRetry}
                          </button>
                        )}
                      </p>
                    )}
                    {!!m.sources?.length && m.state !== 'error' && (
                      <div className="chat-sources">
                        <span>{t.chatSources}</span>
                        {m.sources.map((s) => (
                          <button key={s.id} type="button" onClick={() => jump(s.id)} title={s.excerpt}>
                            <FileText size={12} />
                            {fmt(t.chatClauseN, { n: s.index })}
                            {s.heading && <em>{s.heading}</em>}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>

        <form className="chat-composer" onSubmit={submit}>
          {cooling && quota && (
            <div className="chat-limit" role="status">
              <span className="chat-limit-icon" aria-hidden="true">
                <Clock size={16} />
              </span>
              <div>
                <strong>{t.chatLimitTitle}</strong>
                <p>
                  {fmt(t.chatLimitText, { limit: quota.limit })}{' '}
                  <span className="chat-countdown" aria-live="off">
                    {countdown(quota.resetAt - now, { h: t.chatUnitH, m: t.chatUnitM, s: t.chatUnitS })}
                  </span>
                </p>
              </div>
            </div>
          )}
          <div className="chat-input">
            <label className="sr-only" htmlFor="chat-question">
              {t.chatLabel}
            </label>
            <textarea
              id="chat-question"
              ref={field}
              rows={1}
              maxLength={1000}
              value={input}
              placeholder={cooling ? t.chatLimitPlaceholder : t.chatPlaceholder}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={keys}
              disabled={!ready}
            />
            <button
              type="submit"
              className={`chat-send ${sending ? 'stop' : ''}`}
              disabled={!sending && (!ready || !input.trim())}
              aria-label={sending ? t.chatStop : t.chatSend}
              title={sending ? t.chatStop : t.chatSend}
            >
              {sending ? <Square size={14} /> : <ArrowUp size={18} />}
            </button>
          </div>
          <div className="chat-meta">
            <span role="status">{status}</span>
            <span className="chat-side">
              {quota && !cooling && (
                <span className={`chat-left ${quota.remaining <= 1 ? 'low' : ''}`}>
                  {fmt(t.chatQuotaLeft, { n: quota.remaining, limit: quota.limit })}
                </span>
              )}
              <span className="chat-hint">
                <kbd>Enter</kbd> {t.chatEnter}
              </span>
            </span>
          </div>
        </form>
      </aside>
    </>
  );
}

const BULLET = /^\s*([-*•]|\d+[.)])\s+/;
const INLINE = /(\*\*[^*\n]+\*\*|`[^`\n]+`|(?:Clauses?|clauses?|शर्त(?:ों)?)\s+\d{1,3})/;

/** Minimal, safe formatting for answers: paragraphs, bullet and numbered lists, bold, code and clause links. */
function Rich({ text, link }: { text: string; link: (label: string, n: number, key: string) => ReactNode }) {
  function inline(line: string, key: string) {
    return line.split(INLINE).map((part, i) => {
      const k = `${key}-${i}`;
      if (part.startsWith('**') && part.endsWith('**') && part.length > 4)
        return <strong key={k}>{part.slice(2, -2)}</strong>;
      if (part.startsWith('`') && part.endsWith('`') && part.length > 2)
        return <code key={k}>{part.slice(1, -1)}</code>;
      const cite = /(\d{1,3})$/.exec(part);
      if (cite && INLINE.test(part) && !part.startsWith('*')) return link(part, Number(cite[1]), k);
      return <Fragment key={k}>{part}</Fragment>;
    });
  }
  // Group lines into paragraphs and lists; a blank line ends a paragraph.
  const groups: { list: boolean; ordered: boolean; lines: string[] }[] = [];
  for (const raw of text.replace(/\r/g, '').split('\n')) {
    const marker = BULLET.exec(raw);
    const last = groups[groups.length - 1];
    if (!raw.trim()) {
      if (last && !last.list) groups.push({ list: false, ordered: false, lines: [] });
    } else if (marker) {
      const ordered = /\d/.test(marker[1]);
      if (last?.list && last.ordered === ordered) last.lines.push(raw.slice(marker[0].length));
      else groups.push({ list: true, ordered, lines: [raw.slice(marker[0].length)] });
    } else if (last && !last.list) last.lines.push(raw.replace(/^#+\s*/, ''));
    else groups.push({ list: false, ordered: false, lines: [raw.replace(/^#+\s*/, '')] });
  }
  return (
    <>
      {groups
        .filter((g) => g.lines.length)
        .map((g, b) => {
          if (g.list) {
            const items = g.lines.map((l, i) => <li key={i}>{inline(l, `${b}-${i}`)}</li>);
            return g.ordered ? <ol key={b}>{items}</ol> : <ul key={b}>{items}</ul>;
          }
          return (
            <p key={b}>
              {g.lines.map((l, i) => (
                <Fragment key={i}>
                  {i > 0 && <br />}
                  {inline(l, `${b}-${i}`)}
                </Fragment>
              ))}
            </p>
          );
        })}
    </>
  );
}
