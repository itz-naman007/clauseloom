import { Check, FileText } from 'lucide-react';

/** The ClauseLoom wordmark; the header shows the full mark, the footer the text only. */
export default function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <a className="brand" href="/" aria-label="ClauseLoom home">
      {!compact && (
        <span className="brand-icon">
          <FileText size={23} />
          <Check size={12} />
        </span>
      )}
      clause<span className="brand-light">loom</span>
      {!compact && <span className="beta">BETA</span>}
    </a>
  );
}
