import { AlertTriangle, Info } from 'lucide-react';
import type { Dict } from '../../lib/i18n';
import type { Risk, Summary } from '../../lib/types';
import RiskBadge from '../ui/RiskBadge';

const levels: Risk[] = ['high', 'medium', 'low'];

function band(score: number): Risk {
  if (score > 55) return 'high';
  if (score > 25) return 'medium';
  return 'low';
}

export default function SummaryCard({ summary, t }: { summary: Summary; t: Dict }) {
  return (
    <section className="summary-card card">
      <div className={`score-gauge ${band(summary.overall_score)}`}>
        <strong>
          {summary.overall_score}
          <small>/ 100</small>
        </strong>
        <span>{t.reviewScore}</span>
      </div>
      <div className="summary-main">
        <span className="eyebrow">{t.bigPicture}</span>
        <h2>{summary.label}</h2>
        <p>{summary.verdict}</p>
        <div className="risk-counts">
          {levels.map((level) => (
            <span key={level}>
              <RiskBadge level={level} t={t} />
              <b>{summary.counts[level]}</b>
            </span>
          ))}
        </div>
        <details className="score-explanation">
          <summary>
            <Info size={13} /> {t.howReadTitle}
          </summary>
          <p>{t.howRead}</p>
          <code>{summary.formula}</code>
        </details>
      </div>
      <div className="top-concerns">
        <h3>{t.startWith}</h3>
        {summary.top_flags.length ? (
          summary.top_flags.map((f, i) => (
            <p key={i}>
              <AlertTriangle size={14} />
              {f.category}: {f.explanation_template}
            </p>
          ))
        ) : (
          <p>{t.noFlags}</p>
        )}
      </div>
    </section>
  );
}
