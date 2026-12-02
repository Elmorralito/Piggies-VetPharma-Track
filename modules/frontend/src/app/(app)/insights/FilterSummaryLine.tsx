/** Collapsed filter summary as scan-friendly chips (middle-dot segments). */
export function FilterSummaryLine({ text }: { text: string }) {
  const parts = text
    .split(" · ")
    .map((part) => part.trim())
    .filter(Boolean);
  if (parts.length <= 1) {
    return (
      <span className="vp-insights-filters__current vp-insights-filters__current--chips">
        <span className="vp-insights-filters__summary-chip">{text}</span>
      </span>
    );
  }
  return (
    <span className="vp-insights-filters__current vp-insights-filters__current--chips">
      {parts.map((part, index) => (
        <span key={`${index}-${part}`} className="vp-insights-filters__summary-chip">
          {part}
        </span>
      ))}
    </span>
  );
}
