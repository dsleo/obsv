/** Three distinct voices converge into one synthesized signal. */
export function BrandMark({ size = 20 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M3.5 5.5H6c4.8 0 5 6.5 11 6.5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
      <path d="M3.5 12h13.5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
      <path d="M3.5 18.5H6c4.8 0 5-6.5 11-6.5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
      <circle cx="20.5" cy="12" r="2" fill="var(--orange)" />
    </svg>
  );
}
