import type { Dict } from '../../lib/i18n';
import { fmt } from '../../lib/types';
import { delay } from './motion';

export default function Stats({ t, ttl }: { t: Dict; ttl: number }) {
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
