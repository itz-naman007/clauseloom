/** Eyebrow and heading shared by the landing sections. */
export default function SectionIntro({ id, eyebrow, title }: { id: string; eyebrow: string; title: string }) {
  return (
    <div className="section-intro" data-reveal>
      <span className="eyebrow">{eyebrow}</span>
      <h2 id={id}>{title}</h2>
    </div>
  );
}
