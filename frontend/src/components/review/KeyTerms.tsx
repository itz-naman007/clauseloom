import { Info } from 'lucide-react';
import type { Dict } from '../../lib/i18n';

export default function KeyTerms({ terms, t }: { terms: Record<string, string | null>; t: Dict }) {
  return (
    <section>
      <div className="section-heading">
        <h2>{t.keyTerms}</h2>
        <span>{t.extracted}</span>
      </div>
      <div className="terms-grid">
        {Object.entries(terms).map(([key, value]) => (
          <div key={key}>
            <span title={t.termHint}>
              {t.terms[key as keyof typeof t.terms] || key}
              <Info size={12} />
            </span>
            <strong className={value ? '' : 'missing'}>{value || t.notFound}</strong>
          </div>
        ))}
      </div>
    </section>
  );
}
