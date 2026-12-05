import { Fragment, type ReactNode } from 'react';
import { Check, FileText, LockKeyhole, MessageCircleQuestion, ShieldCheck } from 'lucide-react';
import type { Dict, Lang } from '../../lib/i18n';
import RiskBadge from '../ui/RiskBadge';
import { delay } from './motion';

type Props = { t: Dict; lang: Lang; hosted: boolean; upload: ReactNode };

export default function Hero({ t, lang, hosted, upload }: Props) {
  const words = t.headline.split(' ');
  const accentFrom = words.length - t.headlineAccent;
  const copyDelay = words.length * 70;
  return (
    <section className="hero">
      <div className="hero-copy">
        <span className="eyebrow pill load-in">
          <span className="dot live" /> {t.eyebrow}
        </span>
        <h1 className="hero-title" aria-label={t.headline}>
          {words.map((word, i) => (
            <Fragment key={`${word}-${i}`}>
              <span
                className={`word${i >= accentFrom ? ' accent' : ''}`}
                aria-hidden="true"
                style={delay(120 + i * 70)}
              >
                {word}
              </span>{' '}
            </Fragment>
          ))}
        </h1>
        <p className="lede load-in" style={delay(200 + copyDelay)}>
          {t.subline}
        </p>
        <div className="hero-badges load-in" style={delay(300 + copyDelay)}>
          <span>
            <ShieldCheck size={16} />
            {hosted ? t.badgeHosted : t.badgeLocal}
          </span>
          <span>
            <LockKeyhole size={15} />
            {t.badgeSignup}
          </span>
        </div>
        <ContractDemo t={t} lang={lang} />
      </div>
      <div className="hero-upload load-in" style={delay(260)}>
        {upload}
      </div>
    </section>
  );
}

/** A decorative replay of what a review shows: a highlighted clause and its explanation. */
function ContractDemo({ t, lang }: { t: Dict; lang: Lang }) {
  return (
    <div className="contract-demo" aria-hidden="true">
      <div className="demo-page">
        <div className="mini-label">
          <FileText size={15} /> {t.previewLabel}
        </div>
        <span className="fake-line" />
        <span className="fake-line short" />
        <p className="demo-clause" lang="en">
          <mark>{t.demoClause}</mark>
        </p>
        <span className="fake-line" />
        <span className="fake-line shorter" />
      </div>
      <div className="demo-explain" lang={lang}>
        <div className="demo-head">
          <RiskBadge level="high" t={t} />
          <span className="demo-category">{t.demoCategory}</span>
        </div>
        <p>{t.demoExplain}</p>
        <small>
          <MessageCircleQuestion size={13} />
          {t.demoAsk}
        </small>
      </div>
      <div className="demo-verified">
        <Check size={13} />
        {t.demoVerified}
      </div>
    </div>
  );
}
