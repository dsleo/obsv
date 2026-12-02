/** Paired French quotation marks with the orange point that anchors the synthesis. */
export function BrandMark({ size = 24 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="m9 5.5-5 6.5 5 6.5M17 5.5 12 12l5 6.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="20.5" cy="12" r="2" fill="var(--orange)" />
    </svg>
  );
}
