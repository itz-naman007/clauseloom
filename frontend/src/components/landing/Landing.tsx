import { useRef, type ReactNode } from 'react';
import type { Dict, Lang, SampleKind } from '../../lib/i18n';
import ClosingCta from './ClosingCta';
import Features from './Features';
import Hero from './Hero';
import HowItWorks from './HowItWorks';
import { useReveal } from './motion';
import PrivacyNote from './PrivacyNote';
import Screening from './Screening';
import Stats from './Stats';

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

/** The start screen. Sections run from the main action down to supporting detail. */
export default function Landing({ t, lang, hosted, providerName, ttl, busy, upload, onSample, onPrivacy }: Props) {
  const root = useRef<HTMLDivElement>(null);
  useReveal(root);
  return (
    <div className="landing" ref={root}>
      <div className="backdrop" aria-hidden="true">
        <span className="orb orb-a" />
        <span className="orb orb-b" />
        <span className="grid-lines" />
      </div>
      <Hero t={t} lang={lang} hosted={hosted} upload={upload} />
      <Stats t={t} ttl={ttl} />
      <HowItWorks t={t} hosted={hosted} />
      <Features t={t} ttl={ttl} />
      <Screening t={t} />
      <PrivacyNote t={t} hosted={hosted} providerName={providerName} ttl={ttl} onPrivacy={onPrivacy} />
      <ClosingCta t={t} busy={busy} onSample={onSample} />
    </div>
  );
}
