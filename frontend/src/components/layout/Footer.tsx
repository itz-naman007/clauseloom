import { Leaf } from 'lucide-react';
import type { Dict } from '../../lib/i18n';
import { fmt, type Health } from '../../lib/types';
import Brand from '../ui/Brand';
import { scrollToId } from '../landing/motion';

type Props = {
  t: Dict;
  active: boolean;
  health: Health | null;
  hosted: boolean;
  providerName: string;
  onPrivacy: () => void;
};

export default function Footer({ t, active, health, hosted, providerName, onPrivacy }: Props) {
  const ready = !!health?.model_loaded;
  function status() {
    if (!health) return t.checking;
    if (health.warming) return t.warmingShort;
    if (!ready) return t.offline;
    return hosted ? fmt(t.hostedFooter, { provider: providerName }) : t.local;
  }
  return (
    <footer className="site-footer">
      <div className="footer-brand">
        <Brand compact />
        <p>{t.clear}</p>
      </div>
      <nav className="footer-links" aria-label={t.footerNav}>
        {!active && <button onClick={() => scrollToId('how-it-works')}>{t.how}</button>}
        <button onClick={onPrivacy}>{t.private}</button>
        <a href="/privacy.html">{t.privacyPolicy}</a>
      </nav>
      <div className="footer-status">
        <span className={`dot ${ready ? '' : 'warn'}`} />
        {health?.model || 'Local SLM'} · {status()}
        <Leaf size={14} />
      </div>
    </footer>
  );
}
