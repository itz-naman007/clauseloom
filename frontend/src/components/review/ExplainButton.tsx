import { Sparkles } from 'lucide-react';
import type { Dict } from '../../lib/i18n';
import type { ClauseResult } from '../../lib/types';

/** Which on-demand explanations are in flight or failed, shared by the flag and clause lists. */
export type ExplainState = {
  pending: Record<string, boolean>;
  failed: Record<string, string>;
  ask: (id: string) => void;
};

/** "Explain this clause": only for clauses the server allows (on demand, or retrying a failed explanation). */
export default function ExplainButton({ result, t, state }: { result: ClauseResult; t: Dict; state: ExplainState }) {
  if (result.ai_available || !result.ai_requestable) return null;
  const id = result.clause.id;
  const pending = !!state.pending[id];
  return (
    <div className="explain-row">
      <button className="explain-button" disabled={pending} aria-busy={pending} onClick={() => state.ask(id)}>
        <Sparkles size={14} />
        {pending ? t.explaining : t.explainClause}
      </button>
      {state.failed[id] && <small role="status">{state.failed[id]}</small>}
    </div>
  );
}
