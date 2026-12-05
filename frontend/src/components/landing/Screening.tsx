import { BriefcaseBusiness, House, Sparkles } from 'lucide-react';
import type { Dict } from '../../lib/i18n';
import { delay } from './motion';
import SectionIntro from './SectionIntro';

export default function Screening({ t }: { t: Dict }) {
  const panels = [
    { Icon: House, title: t.rental, checks: t.rentalChecks },
    { Icon: BriefcaseBusiness, title: t.freelance, checks: t.freelanceChecks },
  ];
  return (
    <section className="landing-section" aria-labelledby="screening-title">
      <SectionIntro id="screening-title" eyebrow={t.screenEyebrow} title={t.screenTitle} />
      <div className="screen-panels">
        {panels.map(({ Icon, title, checks }) => (
          <div key={title} className="screen-panel card" data-reveal>
            <h3>
              <span className="icon-tile">
                <Icon size={19} />
              </span>
              {title}
            </h3>
            <ul className="check-list">
              {checks.map((check, i) => (
                <li key={check} style={delay(120 + i * 35)}>
                  {check}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <p className="screen-note" data-reveal>
        <Sparkles size={14} />
        {t.screenNote}
      </p>
    </section>
  );
}
