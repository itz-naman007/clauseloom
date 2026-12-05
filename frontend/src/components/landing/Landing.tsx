import { Fragment, useRef, type ReactNode } from 'react';
import {
  ArrowRight, ArrowUpRight, BriefcaseBusiness, Check, CircleAlert, FileDown, FileText, Gauge, House, Languages,
  LockKeyhole, MessageCircleQuestion, ScanLine, ShieldCheck, Sparkles, TriangleAlert,
} from 'lucide-react';
import { fmt } from '../../lib/types';
import { delay, scrollToId, spotlight, useReveal } from './motion';
import type { Dict, Lang, SampleKind } from './types';

type Props = {
  t: Dict;
  lang: Lang;
  hosted: boolean;
  providerName: string;
  ttl: number;
  busy: boolean;
  /** The upload card, owned by App because it drives the analysis state. */
  upload: ReactNode;
  onSample: (kind: SampleKind) => void;
  onPrivacy: () => void;
};

export default function Landing({ t, lang, hosted, providerName, ttl, busy, upload, onSample, onPrivacy }: Props) {
  const root = useRef<HTMLDivElement>(null);
  useReveal(root);
  function focusUpload() {
    scrollToId('upload', 'center');
    document.getElementById('upload-input')?.focus({ preventScroll: true });
  }
  return (
    <div className="landing" ref={root}>
      <Backdrop />
      <Hero t={t} lang={lang} hosted={hosted} upload={upload} />
      <Stats t={t} ttl={ttl} />
      <Features t={t} ttl={ttl} />
      <Screening t={t} />
      <section className="privacy-strip" data-reveal>
        <span className="privacy-icon"><LockKeyhole size={23} /></span>
        <div>
          <strong>{t.privacy}</strong>
          <p>{hosted ? fmt(t.privacyTextHosted, { provider: providerName }) : t.privacyText} {fmt(t.sessionsExpire, { n: ttl })}</p>
        </div>
        <button onClick={onPrivacy}>{t.protectLink} <ArrowUpRight size={16} /></button>
      </section>
      <HowItWorks t={t} hosted={hosted} />
      <section className="cta" data-reveal aria-labelledby="cta-title">
        <div className="cta-glow" aria-hidden="true" />
        <h2 id="cta-title">{t.ctaTitle}</h2>
        <p>{t.ctaText}</p>
        <div className="cta-actions">
          <button className="primary" onClick={focusUpload}>{t.ctaUpload}<ArrowRight size={18} /></button>
          <button className="ghost" disabled={busy} onClick={() => onSample('rental')}><House size={17} />{t.ctaSample}</button>
        </div>
      </section>
    </div>
  );
}

function Backdrop() {
  return (
    <div className="backdrop" aria-hidden="true">
      <span className="orb orb-a" />
      <span className="orb orb-b" />
      <span className="grid-lines" />
    </div>
  );
}

function Hero({ t, lang, hosted, upload }: { t: Dict; lang: Lang; hosted: boolean; upload: ReactNode }) {
  const words = t.headline.split(' ');
  const accentFrom = words.length - t.headlineAccent;
  return (
    <section className="hero">
      <div className="hero-copy">
        <span className="eyebrow pill load-in"><span className="dot live" /> {t.eyebrow}</span>
        <h1 aria-label={t.headline}>
          {words.map((word, i) => (
            <Fragment key={`${word}-${i}`}>
              <span className={`word${i >= accentFrom ? ' accent' : ''}`} aria-hidden="true" style={delay(120 + i * 70)}>{word}</span>{' '}
            </Fragment>
          ))}
        </h1>
        <p className="lede load-in" style={delay(200 + words.length * 70)}>{t.subline}</p>
        <div className="hero-badges load-in" style={delay(300 + words.length * 70)}>
          <span><ShieldCheck size={16} />{hosted ? t.badgeHosted : t.badgeLocal}</span>
          <span><LockKeyhole size={15} />{t.badgeSignup}</span>
        </div>
        <ContractDemo t={t} lang={lang} />
      </div>
      <div className="hero-upload load-in" style={delay(260)}>{upload}</div>
    </section>
  );
}

/** A small, decorative replay of what a review shows: a highlighted clause and its explanation. */
function ContractDemo({ t, lang }: { t: Dict; lang: Lang }) {
  return (
    <div className="contract-demo" aria-hidden="true">
      <div className="demo-page">
        <div className="mini-label"><FileText size={15} /> {t.previewLabel}</div>
        <span className="fake-line" />
        <span className="fake-line short" />
        <p className="demo-clause" lang="en"><mark>{t.demoClause}</mark></p>
        <span className="fake-line" />
        <span className="fake-line shorter" />
      </div>
      <div className="demo-explain" lang={lang}>
        <div className="demo-head">
          <span className="risk-chip high"><CircleAlert size={13} />{t.high}</span>
          <span className="demo-category">{t.demoCategory}</span>
        </div>
        <p>{t.demoExplain}</p>
        <small><MessageCircleQuestion size={13} />{t.demoAsk}</small>
      </div>
      <div className="demo-verified"><Check size={13} />{t.demoVerified}</div>
    </div>
  );
}

function Stats({ t, ttl }: { t: Dict; ttl: number }) {
  const items: [string, string][] = [
    [t.statFormats, t.statFormatsLabel],
    [t.statLangs, t.statLangsLabel],
    [fmt(t.statTtl, { n: ttl }), t.statTtlLabel],
    [t.statZero, t.statZeroLabel],
  ];
  return (
    <section className="stats" aria-label={t.private}>
      {items.map(([value, label], i) => (
        <div key={label} data-reveal style={delay(i * 70)}>
          <strong>{value}</strong>
          <span>{label}</span>
        </div>
      ))}
    </section>
  );
}

function Features({ t, ttl }: { t: Dict; ttl: number }) {
  const severities = ['high', 'high', 'medium'] as const;
  const cards: [typeof Gauge, string, string, string][] = [
    [ShieldCheck, t.feat2t, t.feat2b, ''],
    [Languages, t.feat3t, t.feat3b, ''],
    [MessageCircleQuestion, t.feat4t, t.feat4b, ''],
    [ScanLine, t.feat5t, t.feat5b, ''],
    [FileDown, t.feat6t, fmt(t.feat6b, { n: ttl }), 'wide'],
  ];
  return (
    <section className="features" id="features" aria-labelledby="features-title">
      <div className="section-intro" data-reveal>
        <span className="eyebrow">{t.featEyebrow}</span>
        <h2 id="features-title">{t.featTitle}</h2>
      </div>
      <div className="bento" onPointerMove={spotlight}>
        <article className="feature hero-feature" data-reveal data-spotlight>
          <span className="feature-icon"><Gauge size={21} /></span>
          <h3>{t.feat1t}</h3>
          <p>{t.feat1b}</p>
          <ul className="flag-stack" aria-label={t.flags}>
            {t.feat1Items.map((item, i) => (
              <li key={item} style={delay(240 + i * 110)}>
                <TriangleAlert size={15} className={severities[i]} />
                <span>{item}</span>
                <b className={`risk-chip ${severities[i]}`}>{t[severities[i]]}</b>
              </li>
            ))}
          </ul>
        </article>
        {cards.map(([Icon, title, body, size], i) => (
          <article key={title} className={`feature ${size}`} data-reveal data-spotlight style={delay((i % 3) * 80)}>
            <span className="feature-icon"><Icon size={21} /></span>
            <h3>{title}</h3>
            <p>{body}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

function Screening({ t }: { t: Dict }) {
  const panels: [typeof House, string, string[]][] = [
    [House, t.rental, t.rentalChecks],
    [BriefcaseBusiness, t.freelance, t.freelanceChecks],
  ];
  return (
    <section className="screening" aria-labelledby="screening-title">
      <div className="section-intro" data-reveal>
        <span className="eyebrow">{t.screenEyebrow}</span>
        <h2 id="screening-title">{t.screenTitle}</h2>
      </div>
      <div className="screen-panels">
        {panels.map(([Icon, title, checks]) => (
          <div key={title} className="screen-panel" data-reveal>
            <h3><span className="feature-icon"><Icon size={19} /></span>{title}</h3>
            <ul>
              {checks.map((check, i) => <li key={check} style={delay(120 + i * 35)}>{check}</li>)}
            </ul>
          </div>
        ))}
      </div>
      <p className="screen-note" data-reveal><Sparkles size={14} />{t.screenNote}</p>
    </section>
  );
}

function HowItWorks({ t, hosted }: { t: Dict; hosted: boolean }) {
  const steps: [typeof FileText, string, string, string][] = [
    [FileText, '01', t.how1t, t.how1b],
    [Sparkles, '02', t.how2t, hosted ? t.how2bHosted : t.how2b],
    [ShieldCheck, '03', t.how3t, t.how3b],
  ];
  return (
    <section className="how" id="how-it-works" aria-labelledby="how-title">
      <div className="section-intro" data-reveal>
        <span className="eyebrow">{t.howEyebrow}</span>
        <h2 id="how-title">{t.howTitle}</h2>
      </div>
      <div className="how-grid" data-reveal>
        {steps.map(([Icon, num, title, body], i) => (
          <article key={num} style={delay(150 + i * 140)}>
            <span className="how-icon"><Icon size={21} /></span>
            <small>{num}</small>
            <h3>{title}</h3>
            <p>{body}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
