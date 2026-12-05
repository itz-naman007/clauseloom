import { useEffect, useRef, type MouseEvent, type RefObject } from 'react';
import { Check, ShieldCheck, X } from 'lucide-react';
import type { Dict } from '../../lib/i18n';
import { fmt } from '../../lib/types';

type Props = {
  t: Dict;
  open: boolean;
  onClose: () => void;
  hosted: boolean;
  providerName: string;
  ttl: number;
  /** Receives focus again when the dialog closes. */
  returnFocus: RefObject<HTMLButtonElement | null>;
};

export default function PrivacyDialog({ t, open, onClose, hosted, providerName, ttl, returnFocus }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const provider = { provider: providerName };

  useEffect(() => {
    if (open) dialog.current?.showModal();
    else dialog.current?.close();
  }, [open]);

  // A click on the backdrop lands on the dialog element itself, outside its content box.
  function backdropClick(e: MouseEvent<HTMLDialogElement>) {
    const r = e.currentTarget.getBoundingClientRect();
    const outside = e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    if (e.target === e.currentTarget && outside) onClose();
  }

  return (
    <dialog
      ref={dialog}
      onCancel={onClose}
      onClose={() => {
        onClose();
        returnFocus.current?.focus();
      }}
      onClick={backdropClick}
    >
      <button className="modal-close icon-button" onClick={onClose} aria-label="Close privacy details">
        <X />
      </button>
      <ShieldCheck size={30} />
      <h2>{t.modalTitle}</h2>
      <p>{hosted ? fmt(t.modalP1Hosted, provider) : t.modalP1}</p>
      <p>{fmt(t.modalP2, { n: ttl })}</p>
      <p>{t.modalP3}</p>
      <p>
        <strong>{hosted ? t.modalWhyHosted : t.modalWhy}</strong> {hosted ? t.modalWhyTextHosted : t.modalWhyText}
      </p>
      <p>
        <a href="/privacy.html">{t.privacyPolicy}</a>
      </p>
      <button className="primary" onClick={onClose}>
        {t.gotIt} <Check size={16} />
      </button>
    </dialog>
  );
}
