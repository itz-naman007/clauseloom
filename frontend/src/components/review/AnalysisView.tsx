import type { ReactNode } from 'react';
import { Check, LockKeyhole } from 'lucide-react';
import type { Dict } from '../../lib/i18n';
import { fmt } from '../../lib/types';

export const STAGES = ['extracting', 'segmenting', 'analyzing', 'summarizing'];

export type Status = { stage: string; completed?: number; total?: number; notice?: string };

type Props = {
  t: Dict;
  done: boolean;
  busy: boolean;
  filename: string;
  status: Status;
  clauseCount?: number;
  warming: boolean;
  /** A reconnect or server notice shown under the progress bar. */
  notice?: string;
  warnings: string[];
  children: ReactNode;
};

export default function AnalysisView({
  t,
  done,
  busy,
  filename,
  status,
  clauseCount,
  warming,
  notice,
  warnings,
  children,
}: Props) {
  return (
    <section className="analysis">
      <div className="analysis-heading">
        <div>
          <span className="eyebrow">{t.reviewEyebrow}</span>
          <h1 className="analysis-title">{done ? t.results : t.working}</h1>
          <p>{filename}</p>
        </div>
        <span className="secure-label">
          <LockKeyhole size={15} /> {t.inMemory}
        </span>
      </div>
      {busy && <ProgressCard t={t} status={status} clauseCount={clauseCount} warming={warming} notice={notice} />}
      {warnings.map((w) => (
        <div key={w} className="alert">
          {w}
        </div>
      ))}
      {children}
    </section>
  );
}

type ProgressProps = { t: Dict; status: Status; clauseCount?: number; warming: boolean; notice?: string };

function ProgressCard({ t, status, clauseCount, warming, notice }: ProgressProps) {
  const stage = STAGES.indexOf(status.stage);
  const total = status.total || clauseCount || 1;
  const labels = [t.read, t.segment, t.check, t.summary];
  let message = warming ? t.warming : t.preparing;
  if (status.completed && status.total) message = fmt(t.progressClause, { n: status.completed, total: status.total });
  return (
    <div className="progress-card card" aria-live="polite">
      <div className="progress-steps">
        {labels.map((label, i) => (
          <span key={label} className={i <= stage ? 'current' : ''}>
            <b>{i < stage ? <Check size={14} /> : i + 1}</b>
            {label}
          </span>
        ))}
      </div>
      <progress max={total} value={stage >= 3 ? total : status.completed || 0} />
      <p>{message}</p>
      {notice && <small>{notice}</small>}
    </div>
  );
}
