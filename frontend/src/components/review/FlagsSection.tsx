import { useState } from 'react';
import { ArrowUpRight, Copy, Scale, Sparkles } from 'lucide-react';
import { dictionaries, type Dict } from '../../lib/i18n';
import { weights, type ClauseResult, type Flag, type Reference, type Risk } from '../../lib/types';
import RiskBadge from '../ui/RiskBadge';
import ExplainButton, { type ExplainState } from './ExplainButton';

const levels: Risk[] = ['high', 'medium', 'low'];

type Props = {
  clauses: ClauseResult[];
  t: Dict;
  explain: ExplainState;
  onJump: (clauseId: string) => void;
  copy: (text: string) => void;
};

/** Flags use rule severity; the clause list below filters on the explanation's risk level instead. */
export default function FlagsSection({ clauses, t, explain, onJump, copy }: Props) {
  const [risk, setRisk] = useState('all');
  const [category, setCategory] = useState('all');
  const [sort, setSort] = useState('risk');

  const categories = [...new Set(clauses.flatMap((c) => c.flags.map((f) => f.category)))];
  const flags = clauses
    .flatMap((c) => c.flags.map((f) => ({ ...f, clause: c.clause, result: c })))
    .filter((f) => (risk === 'all' || f.severity === risk) && (category === 'all' || f.category === category));
  if (sort === 'risk') flags.sort((a, b) => weights[b.severity] - weights[a.severity]);

  return (
    <section>
      <div className="section-heading">
        <h2>
          {t.flags}
          <span className="count">{flags.length}</span>
        </h2>
        <div className="flag-controls">
          <select aria-label="Flag severity" value={risk} onChange={(e) => setRisk(e.target.value)}>
            <option value="all">{t.all}</option>
            {levels.map((k) => (
              <option key={k} value={k}>
                {t[k]}
              </option>
            ))}
          </select>
          <select aria-label="Flag category" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="all">{t.category}</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select aria-label="Sort flags" value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="risk">{t.sort}</option>
            <option value="source">{t.source}</option>
          </select>
        </div>
      </div>
      <div className="flags-grid">
        {flags.map((f, i) => (
          <article className="flag-card card" key={`${f.clause.id}-${f.flag_id}-${i}`}>
            <div className="flag-top">
              <RiskBadge level={f.severity} t={t} />
              <button onClick={() => onJump(f.clause.id)}>
                {t.clause} {f.clause.index}
                <ArrowUpRight size={13} />
              </button>
            </div>
            <h3>{f.category}</h3>
            {f.matched_text ? <blockquote>“{f.matched_text}”</blockquote> : <small>{t.absence}</small>}
            <p>{f.explanation_template}</p>
            {f.result.ai_available ? (
              <div className="ai-box">
                <span>
                  <Sparkles size={12} />
                  {t.plain}
                </span>
                <p>{f.result.explanation.plain_summary}</p>
              </div>
            ) : (
              <ExplainButton result={f.result} t={t} state={explain} />
            )}
            <References flag={f} t={t} />
            <div className="ask-box">
              <span>{t.whatToAsk}</span>
              <p>{f.suggestion_template}</p>
              <button onClick={() => copy(f.suggestion_template)}>
                <Copy size={13} />
                {t.copyQuestion}
              </button>
            </div>
          </article>
        ))}
      </div>
      {!flags.length && <p className="empty">{t.noFlagMatch}</p>}
    </section>
  );
}

function References({ flag, t }: { flag: Flag; t: Dict }) {
  if (!flag.references?.length) return null;
  const hindi = t.legalContext !== dictionaries.en.legalContext;
  const summary = (ref: Reference) => (hindi && ref.summary_hi ? ref.summary_hi : ref.summary);
  const applies = (ref: Reference) => (hindi ? ref.applies_hi || ref.applies : ref.applies);
  return (
    <details className="legal-ref">
      <summary>
        <Scale size={13} />
        {t.legalContext}
        <span>{flag.references.length}</span>
      </summary>
      {flag.references.map((ref) => (
        <div key={ref.id}>
          <strong>{ref.source}</strong>
          <small>{ref.provision}</small>
          <p>{summary(ref)}</p>
          {applies(ref) && <p className="applies">{applies(ref)}</p>}
          <a href={ref.url} target="_blank" rel="noopener noreferrer">
            {t.readSource}
            <ArrowUpRight size={12} />
          </a>
        </div>
      ))}
      <p className="legal-note">{t.legalNote}</p>
    </details>
  );
}
