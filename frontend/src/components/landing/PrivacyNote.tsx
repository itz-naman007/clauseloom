import { ArrowUpRight, LockKeyhole } from 'lucide-react';
import type { Dict } from '../../lib/i18n';
import { fmt } from '../../lib/types';

type Props = { t: Dict; hosted: boolean; providerName: string; ttl: number; onPrivacy: () => void };

export default function PrivacyNote({ t, hosted, providerName, ttl, onPrivacy }: Props) {
  return (
    <section className="privacy-note card" data-reveal aria-label={t.privacy}>
      <span className="icon-tile lg">
        <LockKeyhole size={23} />
      </span>
      <div>
        <strong>{t.privacy}</strong>
        <p>
          {hosted ? fmt(t.privacyTextHosted, { provider: providerName }) : t.privacyText}{' '}
          {fmt(t.sessionsExpire, { n: ttl })}
        </p>
      </div>
      <button onClick={onPrivacy}>
        {t.protectLink} <ArrowUpRight size={16} />
      </button>
    </section>
  );
}
