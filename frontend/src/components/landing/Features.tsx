import { FileDown, Gauge, Languages, MessageCircleQuestion, ScanLine, ShieldCheck, TriangleAlert } from 'lucide-react';
import type { Dict } from '../../lib/i18n';
import { fmt, type Risk } from '../../lib/types';
import RiskBadge from '../ui/RiskBadge';
import { delay, spotlight } from './motion';
import SectionIntro from './SectionIntro';

const demoSeverities: Risk[] = ['high', 'high', 'medium'];

export default function Features({ t, ttl }: { t: Dict; ttl: number }) {
  const cards = [
    { Icon: ShieldCheck, title: t.feat2t, body: t.feat2b, wide: false },
    { Icon: Languages, title: t.feat3t, body: t.feat3b, wide: false },
    { Icon: MessageCircleQuestion, title: t.feat4t, body: t.feat4b, wide: false },
    { Icon: ScanLine, title: t.feat5t, body: t.feat5b, wide: false },
    { Icon: FileDown, title: t.feat6t, body: fmt(t.feat6b, { n: ttl }), wide: true },
  ];
  return (
    <section className="landing-section" id="features" aria-labelledby="features-title">
      <SectionIntro id="features-title" eyebrow={t.featEyebrow} title={t.featTitle} />
      <div className="bento" onPointerMove={spotlight}>
        <article className="feature span-2 card card-interactive" data-reveal data-spotlight>
          <span className="icon-tile">
            <Gauge size={21} />
          </span>
          <h3>{t.feat1t}</h3>
          <p className="landing-copy">{t.feat1b}</p>
          <ul className="flag-stack" aria-label={t.flags}>
            {t.feat1Items.map((item, i) => (
              <li key={item} style={delay(240 + i * 110)}>
                <TriangleAlert size={15} className={demoSeverities[i]} />
                <span>{item}</span>
                <RiskBadge level={demoSeverities[i]} t={t} />
              </li>
            ))}
          </ul>
        </article>
        {cards.map(({ Icon, title, body, wide }, i) => (
          <article
            key={title}
            className={`feature card card-interactive${wide ? ' span-2' : ''}`}
            data-reveal
            data-spotlight
            style={delay((i % 3) * 80)}
          >
            <span className="icon-tile">
              <Icon size={21} />
            </span>
            <h3>{title}</h3>
            <p className="landing-copy">{body}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
