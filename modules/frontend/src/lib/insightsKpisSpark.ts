type MoneyLike = { currency: string; amount: string; previous?: string; change_pct?: string | null };
type SeriesPointLike = { bucket_start: string; money: { currency: string; amount: string }[] };

/**
 * Prefer a bucketed series when present; otherwise a two-point prior→current spark from money deltas.
 * Multi-currency series uses the first delta currency (or the first series currency) so marks stay comparable.
 */
export function sparkValues(
  series: SeriesPointLike[] | undefined | null,
  deltas: MoneyLike[] | undefined | null,
): number[] | null {
  const preferred = deltas?.[0]?.currency ?? series?.[0]?.money?.[0]?.currency;
  if (series && series.length >= 2 && preferred) {
    return series.map((point) => {
      const row = point.money.find((entry) => entry.currency === preferred);
      const value = Number(row?.amount ?? 0);
      return Number.isFinite(value) ? value : 0;
    });
  }
  if (deltas && deltas.length === 1) {
    const row = deltas[0];
    if (row.previous == null || row.previous === "") return null;
    const prior = Number(row.previous);
    const current = Number(row.amount);
    if (!Number.isFinite(prior) || !Number.isFinite(current)) return null;
    return [prior, current];
  }
  return null;
}
