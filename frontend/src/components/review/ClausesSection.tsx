import { FileText, Search } from 'lucide-react';
import type { Dict } from '../../lib/i18n';
import { filtered, type ClauseResult } from '../../lib/types';
import RiskBadge from '../ui/RiskBadge';
import ExplainButton, { type ExplainState } from './ExplainButton';

export type ClauseFilters = { search: string; risk: string; only: boolean };

type Props = {
  clauses: ClauseResult[];
  t: Dict;
  explain: ExplainState;
  filters: ClauseFilters;
  onFilters: (filters: ClauseFilters) => void;
  selected: string;
};

const riskOptions = ['all', 'high', 'medium', 'low'] as const;

export default function ClausesSection({ clauses, t, explain, filters, onFilters, selected }: Props) {
  const visible = filtered(clauses, filters.search, filters.risk, filters.only);
  const count = visible.length === clauses.length ? clauses.length : `${visible.length} / ${clauses.length}`;
  return (
    <section>
      <div className="section-heading">
        <h2>
          {t.clauses}
          <span className="count">{count}</span>
        </h2>
        <label className="search">
          <Search size={16} />
          <input
            type="search"
            placeholder={t.search}
            aria-label={t.search}
            value={filters.search}
            onChange={(e) => onFilters({ ...filters, search: e.target.value })}
          />
        </label>
      </div>
      <div className="clause-filters">
        <div className="chips">
          {riskOptions.map((k) => (
            <button
              key={k}
              aria-pressed={filters.risk === k}
              className={filters.risk === k ? 'active' : ''}
              onClick={() => onFilters({ ...filters, risk: k })}
            >
              {k === 'all' ? t.all : t[k]}
            </button>
          ))}
        </div>
        <label className="checkbox">
          <input
            type="checkbox"
            checked={filters.only}
            onChange={(e) => onFilters({ ...filters, only: e.target.checked })}
          />
          {t.only}
        </label>
      </div>
      {visible.map((r) => (
        <details
          id={r.clause.id}
          className={`clause-card card${selected === r.clause.id ? ' selected' : ''}`}
          key={r.clause.id}
        >
          <summary>
            <span className="clause-number">{String(r.clause.index).padStart(2, '0')}</span>
            <span className="clause-heading">
              {r.clause.heading}
              <small>
                {t.page} {r.clause.page} · {r.confidence === 'grounded' ? t.grounded : t.ruleOnly}
              </small>
            </span>
            <RiskBadge level={r.explanation.risk_level} t={t} />
          </summary>
          <div className="clause-columns">
            <div>
              <h3>
                <FileText size={15} />
                {t.original}
              </h3>
              <p className="original">
                <Highlight text={r.clause.text} quotes={r.flags.map((f) => f.matched_text)} />
              </p>
            </div>
            <div>
              <h3>{t.plain}</h3>
              <p>{r.explanation.plain_summary}</p>
              <p>{r.explanation.why_it_matters}</p>
              {r.explanation.what_to_ask_or_negotiate && (
                <p className="negotiation">{r.explanation.what_to_ask_or_negotiate}</p>
              )}
              <ExplainButton result={r} t={t} state={explain} />
              {!r.ai_requestable && (
                <small>
                  {t.confidence}: {r.confidence}. {r.ai_available ? t.evidenceChecked : t.aiUnavailable}
                </small>
              )}
            </div>
          </div>
        </details>
      ))}
      {!visible.length && <p className="empty">{t.noMatches}</p>}
    </section>
  );
}

/** Marks each flagged quote inside the clause text; overlapping quotes keep the first match. */
function Highlight({ text, quotes }: { text: string; quotes: string[] }) {
  const spans: { start: number; end: number }[] = [];
  for (const q of quotes) {
    const start = q ? text.indexOf(q) : -1;
    if (start >= 0) spans.push({ start, end: start + q.length });
  }
  spans.sort((a, b) => a.start - b.start);
  let at = 0;
  const nodes = [];
  for (const s of spans) {
    if (s.start < at) continue;
    nodes.push(text.slice(at, s.start), <mark key={s.start}>{text.slice(s.start, s.end)}</mark>);
    at = s.end;
  }
  nodes.push(text.slice(at));
  return <>{nodes}</>;
}
