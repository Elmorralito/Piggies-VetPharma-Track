/**
 * Run async work over `items` with at most `concurrency` in flight.
 * Preserves input order in the returned array.
 */
export async function mapPool<T, R>(
  items: readonly T[],
  concurrency: number,
  worker: (item: T, index: number) => Promise<R>,
): Promise<R[]> {
  const limit = Math.max(1, Math.floor(concurrency));
  const results = new Array<R>(items.length);
  let next = 0;

  async function run(): Promise<void> {
    while (next < items.length) {
      const index = next;
      next += 1;
      results[index] = await worker(items[index], index);
    }
  }

  const runners = Array.from({ length: Math.min(limit, items.length) }, () => run());
  await Promise.all(runners);
  return results;
}

/** Like `mapPool`, but one failure does not reject siblings (Promise.allSettled semantics). */
export async function mapPoolSettled<T, R>(
  items: readonly T[],
  concurrency: number,
  worker: (item: T, index: number) => Promise<R>,
): Promise<PromiseSettledResult<R>[]> {
  return mapPool(items, concurrency, async (item, index) => {
    try {
      return { status: "fulfilled" as const, value: await worker(item, index) };
    } catch (reason) {
      return { status: "rejected" as const, reason };
    }
  });
}
