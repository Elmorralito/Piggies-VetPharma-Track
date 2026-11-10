export type MonthlyMoney = { currency: string; amount: string };
export type MonthlyQuantity = { uom: string; quantity: string };
export type MonthlyCell = {
  lines: number;
  quantity: string;
  money?: MonthlyMoney[];
  quantities?: MonthlyQuantity[];
};
export type MonthlyProduct = {
  item_id: string;
  item_code: string;
  item_name: string;
  item_class: string;
  quantity_uom: string;
  cells: MonthlyCell[];
};

function uomKey(value: string): string {
  return value.trim().toLowerCase();
}

function amount(value: string): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

/** One row per product. Lines and money add; each recorded unit keeps its quantity. */
export function mergeMonthlyProducts(products: readonly MonthlyProduct[]): MonthlyProduct[] {
  const order: string[] = [];
  const grouped = new Map<string, MonthlyProduct[]>();
  for (const product of products) {
    const existing = grouped.get(product.item_id);
    if (existing) existing.push(product);
    else {
      grouped.set(product.item_id, [product]);
      order.push(product.item_id);
    }
  }
  return order.map((itemId) => mergeGroup(grouped.get(itemId) ?? []));
}

function mergeGroup(group: readonly MonthlyProduct[]): MonthlyProduct {
  const head = group[0];
  const width = Math.max(...group.map((product) => product.cells.length));
  const cells: MonthlyCell[] = Array.from({ length: width }, (_, index) => {
    let lines = 0;
    const money = new Map<string, number>();
    const quantities = new Map<string, { uom: string; quantity: number }>();
    for (const product of group) {
      const cell = product.cells[index];
      if (!cell) continue;
      lines += cell.lines;
      for (const row of cell.money ?? []) {
        money.set(row.currency, (money.get(row.currency) ?? 0) + amount(row.amount));
      }
      const parts = cell.quantities?.length
        ? cell.quantities
        : [{ uom: product.quantity_uom, quantity: cell.quantity }];
      for (const part of parts) {
        const quantity = amount(part.quantity);
        if (!part.uom.trim() || quantity === 0) continue;
        const key = uomKey(part.uom);
        const current = quantities.get(key);
        if (current) current.quantity += quantity;
        else quantities.set(key, { uom: part.uom.trim(), quantity });
      }
    }
    const listed = [...quantities.values()].sort((left, right) => left.uom.localeCompare(right.uom));
    const base = quantities.get(uomKey(head.quantity_uom))?.quantity ?? 0;
    return {
      lines,
      quantity: String(base),
      money: [...money.entries()]
        .sort(([left], [right]) => left.localeCompare(right))
        .map(([currency, value]) => ({ currency, amount: String(value) })),
      quantities: listed.map((part) => ({ uom: part.uom, quantity: String(part.quantity) })),
    };
  });
  const used = new Map<string, string>();
  for (const cell of cells) {
    for (const part of cell.quantities ?? []) used.set(uomKey(part.uom), part.uom);
  }
  const quantityUom = used.size === 1 ? ([...used.values()][0] ?? head.quantity_uom) : head.quantity_uom;
  return { ...head, quantity_uom: quantityUom, cells };
}
