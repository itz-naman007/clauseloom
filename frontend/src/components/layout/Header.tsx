import type { RefObject } from 'react';
import { Moon, ShieldCheck, Sun } from 'lucide-react';
import type { Dict, Lang } from '../../lib/i18n';
import Brand from '../ui/Brand';
import { scrollToId } from '../landing/motion';

type Props = {
  t: Dict;
  lang: Lang;
  onLang: (lang: Lang) => void;
  dark: boolean;
  onToggleDark: () => void;
  /** True while a review is running or shown; section links and language switching are hidden or locked. */
  active: boolean;
  onPrivacy: () => void;
  privacyTrigger: RefObject<HTMLButtonElement | null>;
};

export default function Header({ t, lang, onLang, dark, onToggleDark, active, onPrivacy, privacyTrigger }: Props) {
  return (
    <header className="site-header">
      <Brand />
      <nav className="site-nav" aria-label="Main">
        {!active && (
          <>
            <button className="text-link desktop" onClick={() => scrollToId('how-it-works')}>
              {t.how}
            </button>
            <button className="text-link desktop" onClick={() => scrollToId('features')}>
              {t.navFeatures}
            </button>
          </>
        )}
        <button className="text-link" aria-label="Privacy details" ref={privacyTrigger} onClick={onPrivacy}>
          <ShieldCheck size={16} />
          <span className="desktop">{t.private}</span>
        </button>
        <button className="icon-button" onClick={onToggleDark} aria-label={dark ? 'Use light mode' : 'Use dark mode'}>
          {dark ? <Sun size={19} /> : <Moon size={19} />}
        </button>
        <select aria-label="Language" value={lang} disabled={active} onChange={(e) => onLang(e.target.value as Lang)}>
          <option value="en">EN</option>
          <option value="hi">हिन्दी</option>
        </select>
      </nav>
    </header>
  );
}
