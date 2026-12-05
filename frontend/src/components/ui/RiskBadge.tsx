import { AlertCircle, AlertTriangle, CheckCircle2 } from 'lucide-react';
import type { Dict } from '../../lib/i18n';
import type { Risk } from '../../lib/types';

const icons = { high: AlertCircle, medium: AlertTriangle, low: CheckCircle2 };

export default function RiskBadge({ level, t }: { level: Risk; t: Dict }) {
  const Icon = icons[level];
  return (
    <span className={`risk-badge ${level}`}>
      <Icon size={14} />
      {t[level]}
    </span>
  );
}
