import { useEffect, useRef, type ReactNode } from "react";

/** A card over the page: focus moves into it, Escape closes it alone, and focus returns to what opened it. */
export function Sheet({ className, label, live, onClose, children }: { className: string; label: string; live?: boolean; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    ref.current?.querySelector<HTMLElement>(".sheet-close")?.focus({ preventScroll: true });
    return () => { if (document.activeElement === document.body && opener?.isConnected) opener.focus({ preventScroll: true }); };
  }, []);
  return <section ref={ref} className={className} aria-label={label} aria-live={live ? "polite" : undefined}
    onKeyDown={event => { if (event.key === "Escape") { event.stopPropagation(); onClose(); } }}>{children}</section>;
}
