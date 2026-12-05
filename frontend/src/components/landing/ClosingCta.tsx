import { ArrowRight, House } from 'lucide-react';
import type { Dict, SampleKind } from '../../lib/i18n';
import { scrollToId } from './motion';

type Props = { t: Dict; busy: boolean; onSample: (kind: SampleKind) => void };

export default function ClosingCta({ t, busy, onSample }: Props) {
  function focusUpload() {
    scrollToId('upload', 'center');
    document.getElementById('upload-input')?.focus({ preventScroll: true });
  }
  return (
    <section className="cta card" data-reveal aria-labelledby="cta-title">
      <div className="cta-glow" aria-hidden="true" />
      <h2 id="cta-title">{t.ctaTitle}</h2>
      <p>{t.ctaText}</p>
      <div className="cta-actions">
        <button className="primary" onClick={focusUpload}>
          {t.ctaUpload}
          <ArrowRight size={18} />
        </button>
        <button className="ghost" disabled={busy} onClick={() => onSample('rental')}>
          <House size={17} />
          {t.ctaSample}
        </button>
      </div>
    </section>
  );
}
