import { FileText, ShieldCheck, Sparkles } from 'lucide-react';
import type { Dict } from '../../lib/i18n';
import { delay, spotlight } from './motion';
import SectionIntro from './SectionIntro';

export default function HowItWorks({ t, hosted }: { t: Dict; hosted: boolean }) {
  const steps = [
    { Icon: FileText, title: t.how1t, body: t.how1b },
    { Icon: Sparkles, title: t.how2t, body: hosted ? t.how2bHosted : t.how2b },
    { Icon: ShieldCheck, title: t.how3t, body: t.how3b },
  ];
  return (
    <section className="landing-section" id="how-it-works" aria-labelledby="how-title">
      <SectionIntro id="how-title" eyebrow={t.howEyebrow} title={t.howTitle} />
      <div className="steps-grid" data-reveal onPointerMove={spotlight}>
        {steps.map(({ Icon, title, body }, i) => (
          <article key={title} className="step card card-interactive" data-spotlight style={delay(150 + i * 140)}>
            <span className="icon-tile">
              <Icon size={21} />
            </span>
            <span className="step-number" aria-hidden="true">
              {String(i + 1).padStart(2, '0')}
            </span>
            <h3>{title}</h3>
            <p className="landing-copy">{body}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
