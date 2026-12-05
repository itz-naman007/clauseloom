import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { Check, ShieldCheck, X } from 'lucide-react';
import Landing from '../components/landing/Landing';
import UploadCard from '../components/landing/UploadCard';
import Footer from '../components/layout/Footer';
import Header from '../components/layout/Header';
import PrivacyDialog from '../components/layout/PrivacyDialog';
import AnalysisView, { STAGES, type Status } from '../components/review/AnalysisView';
import { dictionaries, type Lang, type SampleKind } from '../lib/i18n';
import { fmt, type ClauseResult, type Health, type Info, type Summary } from '../lib/types';

const Results = lazy(() => import('../components/review/Results'));

const THEME_COLOR = { dark: '#09070f', light: '#faf8ff' };
const EVENTS = ['status', 'doc_info', 'clause_result', 'key_terms', 'summary', 'done', 'error'];

function stored(key: string) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}
function store(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* storage unavailable */
  }
}
/** Dark is the default; a saved choice wins. */
function initialDark() {
  const saved = stored('clauseloom-theme');
  return saved ? saved === 'dark' : true;
}

export default function App() {
  // Preferences and upload form
  const [lang, setLang] = useState<Lang>(() => (stored('clauseloom-lang') === 'hi' ? 'hi' : 'en'));
  const [dark, setDark] = useState(initialDark);
  const [file, setFile] = useState<File | null>(null);
  const [kind, setKind] = useState('auto');
  const [redact, setRedact] = useState(false);
  const [privacy, setPrivacy] = useState(false);

  // Analysis session
  const [session, setSession] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [reconnecting, setReconnecting] = useState(false);
  const [status, setStatus] = useState<Status>({ stage: 'extracting' });
  const [info, setInfo] = useState<Info | null>(null);
  const [clauses, setClauses] = useState<ClauseResult[]>([]);
  const [terms, setTerms] = useState<Record<string, string | null>>({});
  const [summary, setSummary] = useState<Summary | null>(null);

  // Server and feedback
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');

  const stream = useRef<EventSource | null>(null);
  const privacyTrigger = useRef<HTMLButtonElement>(null);
  // Incremented whenever a run starts or is discarded, so events from older runs are ignored.
  const generation = useRef(0);
  const t = dictionaries[lang];

  useEffect(() => {
    let active = true;
    const isServerError = (e: string) => e === dictionaries.en.errServer || e === dictionaries.hi.errServer;
    const refresh = () =>
      fetch('/api/health')
        .then((r) => {
          if (!r.ok) throw new Error('Health check failed');
          return r.json();
        })
        .then((value) => {
          if (!active) return;
          setHealth(value);
          setError((e) => (isServerError(e) ? '' : e));
        })
        .catch(() => {
          if (active)
            setError((e) => e || dictionaries[document.documentElement.lang === 'hi' ? 'hi' : 'en'].errServer);
        });
    void refresh();
    const timer = setInterval(refresh, 15000);
    return () => {
      active = false;
      clearInterval(timer);
      stream.current?.close();
    };
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute('content', dark ? THEME_COLOR.dark : THEME_COLOR.light);
  }, [dark]);

  useEffect(() => {
    document.documentElement.lang = lang;
    store('clauseloom-lang', lang);
  }, [lang]);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(''), 3500);
    return () => clearTimeout(timer);
  }, [toast]);

  // A file dropped outside the dropzone would otherwise make the browser navigate away to that file.
  useEffect(() => {
    const block = (e: Event) => e.preventDefault();
    window.addEventListener('dragover', block);
    window.addEventListener('drop', block);
    return () => {
      window.removeEventListener('dragover', block);
      window.removeEventListener('drop', block);
    };
  }, []);

  const maxMb = health?.max_upload_mb || 10;
  const ttl = health?.session_ttl_min || 30;
  // Privacy wording follows the server's real configuration: "hosted" means flagged clauses go to an external AI.
  const hosted = !!health?.provider && health.provider !== 'local';
  const providerName = health?.provider_name || 'an external AI service';
  const active = busy || !!session;

  function toggleDark() {
    setDark((d) => {
      store('clauseloom-theme', d ? 'light' : 'dark');
      return !d;
    });
  }

  function choose(f: File) {
    if (f.size > maxMb * 1024 * 1024) {
      setError(fmt(t.errSize, { n: maxMb }));
      return;
    }
    if (!/\.(pdf|docx|txt|png|jpe?g)$/i.test(f.name)) {
      setError(t.errType);
      return;
    }
    setFile(f);
    setError('');
  }

  function clearResults() {
    setDone(false);
    setClauses([]);
    setInfo(null);
    setTerms({});
    setSummary(null);
    setReconnecting(false);
    setStatus({ stage: 'extracting' });
  }

  function reset() {
    clearResults();
    setSession('');
    setFile(null);
    setBusy(false);
  }

  async function purge() {
    generation.current++;
    stream.current?.close();
    if (session) {
      const r = await fetch(`/api/analyze/${session}`, { method: 'DELETE' });
      if (!r.ok && r.status !== 404) throw new Error(t.errDelete);
    }
    reset();
    setToast(t.deleted);
  }

  async function start(upload: File, selected = kind) {
    const run = ++generation.current;
    clearResults();
    setBusy(true);
    setError('');
    try {
      const data = new FormData();
      data.append('file', upload);
      data.append('doc_type', selected);
      data.append('lang', lang);
      data.append('redact_pii', String(redact));
      const response = await fetch('/api/analyze', { method: 'POST', body: data });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = typeof body.detail === 'string' ? body.detail : null;
        throw new Error(detail || (response.status === 413 ? fmt(t.errSize, { n: maxMb }) : t.errUpload));
      }
      if (run !== generation.current) {
        await fetch(`/api/analyze/${body.session_id}`, { method: 'DELETE' });
        return;
      }
      setSession(body.session_id);
      listen(new EventSource(`/api/analyze/${body.session_id}/stream`), run);
    } catch (err) {
      setError(err instanceof Error ? err.message : t.errStart);
      setBusy(false);
    }
  }

  function listen(events: EventSource, run: number) {
    stream.current = events;
    for (const name of EVENTS) {
      events.addEventListener(name, (event) => {
        if (run !== generation.current) return;
        // Plain Events are connection errors: EventSource retries unless it has closed for good.
        if (!(event instanceof MessageEvent)) {
          if (events.readyState === EventSource.CLOSED) {
            setError(t.errConnection);
            setBusy(false);
            setReconnecting(false);
          } else setReconnecting(true);
          return;
        }
        setReconnecting(false);
        const payload = JSON.parse(event.data);
        switch (name) {
          case 'status':
            // 'waiting' is a keep-alive status; keep the current step instead of resetting the stepper.
            setStatus((s) => ({ ...s, ...payload, stage: STAGES.includes(payload.stage) ? payload.stage : s.stage }));
            break;
          case 'doc_info':
            setInfo(payload);
            break;
          case 'clause_result':
            setClauses((prev) =>
              [...prev.filter((r) => r.clause.id !== payload.clause.id), payload].sort(
                (a, b) => a.clause.index - b.clause.index,
              ),
            );
            break;
          case 'key_terms':
            setTerms(payload);
            break;
          case 'summary':
            setSummary(payload);
            break;
          case 'done':
            setDone(true);
            setBusy(false);
            events.close();
            break;
          case 'error':
            setError(payload.message);
            setBusy(false);
            events.close();
            break;
        }
      });
    }
  }

  async function sample(type: SampleKind) {
    if (busy) return;
    try {
      setBusy(true);
      const r = await fetch(`/api/sample/${type}`);
      if (!r.ok) throw new Error(t.errSample);
      const f = new File([await r.blob()], `sample_${type}.txt`, { type: 'text/plain' });
      setFile(f);
      await start(f, type);
    } catch (e) {
      setError(e instanceof Error ? e.message : t.errSample);
      setBusy(false);
    }
  }

  // Returns an error message to show next to the button, or '' on success.
  async function explainClause(id: string) {
    try {
      const r = await fetch(`/api/analyze/${session}/explain/${encodeURIComponent(id)}`, { method: 'POST' });
      const body = await r.json().catch(() => null);
      if (!r.ok || !body) return r.status === 429 ? t.explainLimit : t.explainFailed;
      setClauses((prev) => prev.map((c) => (c.clause.id === id ? body : c)));
      return '';
    } catch {
      return t.explainFailed;
    }
  }

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setToast(t.copied);
    } catch {
      setError(t.errClipboard);
    }
  }

  const upload = (
    <UploadCard
      t={t}
      file={file}
      maxMb={maxMb}
      kind={kind}
      onKind={setKind}
      lang={lang}
      onLang={setLang}
      redact={redact}
      redactRequired={!!health?.redaction_required}
      onRedact={setRedact}
      busy={busy}
      onFile={choose}
      onAnalyze={() => file && start(file)}
      onSample={sample}
    />
  );

  return (
    <>
      <a href="#main" className="skip-link">
        Skip to content
      </a>
      <Header
        t={t}
        lang={lang}
        onLang={setLang}
        dark={dark}
        onToggleDark={toggleDark}
        active={active}
        onPrivacy={() => setPrivacy(true)}
        privacyTrigger={privacyTrigger}
      />
      <main id="main">
        {error && (
          <div className="alert error" role="alert">
            {error}
            <button onClick={() => setError('')} aria-label="Dismiss error">
              <X size={16} />
            </button>
          </div>
        )}
        {active ? (
          <AnalysisView
            t={t}
            done={done}
            busy={busy}
            filename={info?.filename || file?.name || ''}
            status={status}
            clauseCount={info?.clause_count}
            warming={!!health?.warming}
            notice={reconnecting ? t.reconnecting : status.notice}
            warnings={info?.warnings || []}
          >
            <Suspense fallback={<div className="skeleton" />}>
              <Results
                clauses={clauses}
                terms={terms}
                summary={summary}
                session={session}
                done={done}
                t={t}
                copy={copy}
                onExplain={explainClause}
                onDelete={() => purge().catch((e) => setError(e.message))}
                chat={{
                  lang,
                  docType: info?.doc_type,
                  available: !!health?.chat_available,
                  providerName,
                }}
              />
            </Suspense>
            {!clauses.length && busy && <div className="skeleton" />}
          </AnalysisView>
        ) : (
          <Landing
            t={t}
            lang={lang}
            hosted={hosted}
            providerName={providerName}
            ttl={ttl}
            busy={busy}
            upload={upload}
            onSample={sample}
            onPrivacy={() => setPrivacy(true)}
          />
        )}
        <section className="disclaimer">
          <ShieldCheck size={16} />
          <p>{t.disclaimer}</p>
        </section>
      </main>
      <Footer
        t={t}
        active={active}
        health={health}
        hosted={hosted}
        providerName={providerName}
        onPrivacy={() => setPrivacy(true)}
      />
      <PrivacyDialog
        t={t}
        open={privacy}
        onClose={() => setPrivacy(false)}
        hosted={hosted}
        providerName={providerName}
        ttl={ttl}
        returnFocus={privacyTrigger}
      />
      {toast && (
        <div className="toast" role="status">
          <Check size={16} />
          {toast}
        </div>
      )}
    </>
  );
}
