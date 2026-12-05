import { useState } from 'react';
import type { Dict } from '../../lib/i18n';
import type { ClauseResult, Summary } from '../../lib/types';
import ActionBar from './ActionBar';
import ChatPanel from './ChatPanel';
import ClausesSection, { type ClauseFilters } from './ClausesSection';
import type { ExplainState } from './ExplainButton';
import FlagsSection from './FlagsSection';
import KeyTerms from './KeyTerms';
import SummaryCard from './SummaryCard';

type Props = {
  clauses: ClauseResult[];
  terms: Record<string, string | null>;
  summary: Summary | null;
  session: string;
  done: boolean;
  t: Dict;
  copy: (text: string) => void;
  /** Resolves to an error message to show next to the button, or '' on success. */
  onExplain: (id: string) => Promise<string>;
  onDelete: () => void;
  /** Contract assistant settings: answer language, document type and whether the server offers it. */
  chat: { lang: string; docType?: string; available: boolean; providerName: string };
};

/** Streams in section by section as results arrive; loaded lazily because the landing page doesn't need it. */
export default function Results({ clauses, terms, summary, session, done, t, copy, onExplain, onDelete, chat }: Props) {
  const [filters, setFilters] = useState<ClauseFilters>({ search: '', risk: 'all', only: false });
  const [selected, setSelected] = useState('');
  const [pending, setPending] = useState<Record<string, boolean>>({});
  const [failed, setFailed] = useState<Record<string, string>>({});

  async function ask(id: string) {
    if (pending[id]) return;
    setPending((p) => ({ ...p, [id]: true }));
    setFailed((f) => ({ ...f, [id]: '' }));
    const error = await onExplain(id);
    setPending((p) => ({ ...p, [id]: false }));
    if (error) setFailed((f) => ({ ...f, [id]: error }));
  }
  const explain: ExplainState = { pending, failed, ask };

  // Clears the clause filters so the target is visible, then opens and focuses it.
  function jump(id: string) {
    setSelected(id);
    setFilters({ search: '', risk: 'all', only: false });
    setTimeout(() => {
      const el = document.getElementById(id) as HTMLDetailsElement | null;
      if (!el) return;
      el.open = true;
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      el.querySelector('summary')?.focus({ preventScroll: true });
    }, 30);
  }

  return (
    <>
      {summary && <SummaryCard summary={summary} t={t} />}
      {Object.keys(terms).length > 0 && <KeyTerms terms={terms} t={t} />}
      {!!clauses.length && (
        <>
          <FlagsSection clauses={clauses} t={t} explain={explain} onJump={jump} copy={copy} />
          <ClausesSection
            clauses={clauses}
            t={t}
            explain={explain}
            filters={filters}
            onFilters={setFilters}
            selected={selected}
          />
        </>
      )}
      {session && <ActionBar t={t} session={session} done={done} summary={summary} copy={copy} onDelete={onDelete} />}
      {session && (
        <ChatPanel key={session} t={t} session={session} done={done} clauses={clauses} onJump={jump} {...chat} />
      )}
    </>
  );
}
