import { ArrowUpRight, CheckCircle2, Copy, Download, Trash2 } from 'lucide-react';
import type { Dict } from '../../lib/i18n';
import type { Summary } from '../../lib/types';

type Props = {
  t: Dict;
  session: string;
  done: boolean;
  summary: Summary | null;
  copy: (text: string) => void;
  onDelete: () => void;
};

/** Sticky actions for the current review: report, summary copy and deletion. */
export default function ActionBar({ t, session, done, summary, copy, onDelete }: Props) {
  function copySummary(s: Summary) {
    const top = s.top_flags.map((f) => f.explanation_template).join('\n');
    copy(`${s.label} (${s.overall_score}/100)\n${s.verdict}\n${top}\n${t.disclaimer}`);
  }
  return (
    <div className="action-bar card">
      <span className="session-label action-note">
        <CheckCircle2 size={15} /> {t.staysPrivate}
      </span>
      <div className="action-buttons">
        {done && summary ? (
          <>
            <a className="primary" href={`/api/analyze/${session}/report.pdf`} download>
              <Download size={16} />
              {t.download}
            </a>
            <button className="secondary" onClick={() => copySummary(summary)}>
              <Copy size={15} />
              {t.copy}
            </button>
          </>
        ) : (
          !done && <span className="session-label">{t.reportWait}</span>
        )}
        <button className="danger-link" onClick={onDelete}>
          <Trash2 size={15} />
          {t.delete}
        </button>
        {done && (
          <button className="text-link" onClick={onDelete}>
            {t.another}
            <ArrowUpRight size={14} />
          </button>
        )}
      </div>
    </div>
  );
}
