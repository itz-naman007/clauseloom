import { useEffect, type CSSProperties, type PointerEvent, type RefObject } from 'react';

/** Staggers an entrance animation; the stylesheet reads --d. */
export const delay = (ms: number) => ({ '--d': `${ms}ms` }) as CSSProperties;

export function prefersReducedMotion() {
  try {
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  } catch {
    return false;
  }
}

/** Scrolls to an element, honouring the visitor's reduced-motion setting. */
export function scrollToId(id: string, block: ScrollLogicalPosition = 'start') {
  document.getElementById(id)?.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth', block });
}

/**
 * Reveals every `[data-reveal]` element inside `root` once it scrolls into view.
 * Content stays fully visible when JavaScript, IntersectionObserver or motion is unavailable:
 * elements are only hidden after `reveal-ready` is added here.
 */
export function useReveal(root: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const element = root.current;
    if (!element || !('IntersectionObserver' in window) || prefersReducedMotion()) return;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          entry.target.classList.add('is-visible');
          observer.unobserve(entry.target);
        }
      },
      { rootMargin: '0px 0px -8% 0px', threshold: 0.12 },
    );
    element.querySelectorAll('[data-reveal]').forEach((item) => observer.observe(item));
    element.classList.add('reveal-ready');
    return () => observer.disconnect();
  }, [root]);
}

/** Moves a card's soft spotlight to follow the pointer (CSS reads --x and --y). */
export function spotlight(event: PointerEvent<HTMLElement>) {
  const card = (event.target as HTMLElement).closest<HTMLElement>('[data-spotlight]');
  if (!card) return;
  const rect = card.getBoundingClientRect();
  card.style.setProperty('--x', `${event.clientX - rect.left}px`);
  card.style.setProperty('--y', `${event.clientY - rect.top}px`);
}
