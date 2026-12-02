import type { TabularRow, TabularSheet } from "./tabularDownload";

export type MonthlyMetric = "money" | "quantity" | "lines" | "combined";

export type MonthlyFigure = ReadonlyMap<string, number>;

export type MonthlyCombinedCell = { lines: number; quantity: number; money: number };

export type MonthlyProductRow = {
  item_code: string;
  item_name: string;
  quantity_uom: string;
  figures: readonly MonthlyFigure[];
  /** Per-month slices when ``metric === "combined"``. */
  combined?: readonly MonthlyCombinedCell[];
};

export type MonthlySheetCopy = {
  code: string;
  product: string;
  uom: string;
  total: string;
  allProducts: string;
  title: string;
  purchases?: string;
  quantity?: string;
  money?: string;
};

const NO_CURRENCY = "";

function addFigure(total: Map<string, number>, figure: MonthlyFigure) {
  for (const [key, value] of figure) total.set(key, (total.get(key) ?? 0) + value);
}

function measureKeys(metric: MonthlyMetric, rows: readonly MonthlyProductRow[]): string[] {
  if (metric === "lines") return [NO_CURRENCY];
  const keys = [
    ...new Set(
      rows.flatMap((row) => row.figures.flatMap((figure) => [...figure.keys()].filter((key) => key !== NO_CURRENCY))),
    ),
  ].sort();
  if (metric === "quantity") return keys.length > 1 ? keys : [NO_CURRENCY];
  return keys.length > 0 ? keys : [NO_CURRENCY];
}

function labeledMeasure(currency: string, moneyKeys: readonly string[], metric: MonthlyMetric): boolean {
  if (!currency) return false;
  if (metric === "money") return moneyKeys.length > 1;
  return metric === "quantity";
}

function monthHeader(label: string, currency: string, moneyKeys: readonly string[], metric: MonthlyMetric): string {
  return labeledMeasure(currency, moneyKeys, metric) ? `${label} (${currency})` : label;
}

function totalHeader(label: string, currency: string, moneyKeys: readonly string[], metric: MonthlyMetric): string {
  return labeledMeasure(currency, moneyKeys, metric) ? `${label} (${currency})` : label;
}

function figureValues(figure: MonthlyFigure | undefined, moneyKeys: readonly string[]): (string | number)[] {
  return moneyKeys.map((currency) => {
    const value = figure?.get(currency) ?? 0;
    return value === 0 ? "" : value;
  });
}

/** Build the downloadable sheet for the month-by-month purchases table. */
export function buildMonthlyPurchasesSheet(input: {
  metric: MonthlyMetric;
  months: readonly string[];
  monthLabels: readonly string[];
  rows: readonly MonthlyProductRow[];
  copy: MonthlySheetCopy;
}): TabularSheet {
  const { metric, months, monthLabels, rows, copy } = input;
  if (metric === "combined") {
    const purchaseLabel = copy.purchases ?? "Purchases";
    const quantityLabel = copy.quantity ?? "Quantity";
    const moneyLabel = copy.money ?? "Money";
    const monthHeaders = months.flatMap((_, index) => [
      `${monthLabels[index] ?? months[index]} (${purchaseLabel})`,
      `${monthLabels[index] ?? months[index]} (${quantityLabel})`,
      `${monthLabels[index] ?? months[index]} (${moneyLabel})`,
    ]);
    const totalHeaders = [
      `${copy.total} (${purchaseLabel})`,
      `${copy.total} (${quantityLabel})`,
      `${copy.total} (${moneyLabel})`,
    ];
    const header: TabularRow = [copy.code, copy.product, ...monthHeaders, ...totalHeaders];
    const dataRows: TabularRow[] = rows.map((product) => {
      const slices = product.combined ?? [];
      const totals = slices.reduce(
        (acc, slice) => ({
          lines: acc.lines + slice.lines,
          quantity: acc.quantity + slice.quantity,
          money: acc.money + slice.money,
        }),
        { lines: 0, quantity: 0, money: 0 },
      );
      return [
        product.item_code,
        product.item_name,
        ...months.flatMap((_, index) => {
          const slice = slices[index];
          if (!slice || (slice.lines === 0 && slice.quantity === 0 && slice.money === 0)) return ["", "", ""];
          return [String(slice.lines), String(slice.quantity), String(slice.money)];
        }),
        totals.lines ? String(totals.lines) : "",
        totals.quantity ? String(totals.quantity) : "",
        totals.money ? String(totals.money) : "",
      ];
    });
    const monthTotals = months.map((_, index) =>
      rows.reduce(
        (acc, row) => {
          const slice = row.combined?.[index];
          if (!slice) return acc;
          acc.lines += slice.lines;
          acc.quantity += slice.quantity;
          acc.money += slice.money;
          return acc;
        },
        { lines: 0, quantity: 0, money: 0 },
      ),
    );
    const grand = monthTotals.reduce(
      (acc, slice) => ({
        lines: acc.lines + slice.lines,
        quantity: acc.quantity + slice.quantity,
        money: acc.money + slice.money,
      }),
      { lines: 0, quantity: 0, money: 0 },
    );
    const totalRow: TabularRow = [
      copy.allProducts,
      "",
      ...monthTotals.flatMap((slice) => [
        slice.lines ? String(slice.lines) : "",
        slice.quantity ? String(slice.quantity) : "",
        slice.money ? String(slice.money) : "",
      ]),
      grand.lines ? String(grand.lines) : "",
      grand.quantity ? String(grand.quantity) : "",
      grand.money ? String(grand.money) : "",
    ];
    return { name: copy.title.slice(0, 31), rows: [header, ...dataRows, totalRow] };
  }
  const moneyKeys = measureKeys(metric, rows);
  const quantitySplit = metric === "quantity" && moneyKeys[0] !== NO_CURRENCY;
  const monthHeaders = months.flatMap((_, index) =>
    moneyKeys.map((currency) => monthHeader(monthLabels[index] ?? months[index], currency, moneyKeys, metric)),
  );
  const totalHeaders = moneyKeys.map((currency) => totalHeader(copy.total, currency, moneyKeys, metric));
  const leading = [copy.code, copy.product, ...(metric === "quantity" && !quantitySplit ? [copy.uom] : [])];
  const header: TabularRow = [...leading, ...monthHeaders, ...totalHeaders];

  const dataRows: TabularRow[] = rows.map((product) => {
    const sum = new Map<string, number>();
    for (const figure of product.figures) addFigure(sum, figure);
    return [
      product.item_code,
      product.item_name,
      ...(metric === "quantity" && !quantitySplit ? [product.quantity_uom] : []),
      ...months.flatMap((_, index) => figureValues(product.figures[index], moneyKeys)),
      ...figureValues(sum, moneyKeys),
    ];
  });

  const totalsByMonth = months.map((_, index) => {
    const total = new Map<string, number>();
    for (const row of rows) addFigure(total, row.figures[index] ?? new Map());
    return total;
  });
  const grand = new Map<string, number>();
  for (const total of totalsByMonth) addFigure(grand, total);

  const totalRow: TabularRow | null =
    metric === "quantity"
      ? null
      : [
          copy.allProducts,
          "",
          ...months.flatMap((_, index) => figureValues(totalsByMonth[index], moneyKeys)),
          ...figureValues(grand, moneyKeys),
        ];

  return {
    name: copy.title.slice(0, 31),
    rows: [header, ...dataRows, ...(totalRow ? [totalRow] : [])],
  };
}
