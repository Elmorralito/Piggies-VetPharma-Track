import type { TabularRow, TabularSheet } from "./tabularDownload";

export type MonthlyMetric = "money" | "quantity" | "lines";

export type MonthlyFigure = ReadonlyMap<string, number>;

export type MonthlyProductRow = {
  item_code: string;
  item_name: string;
  quantity_uom: string;
  figures: readonly MonthlyFigure[];
};

export type MonthlySheetCopy = {
  code: string;
  product: string;
  uom: string;
  total: string;
  allProducts: string;
  title: string;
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
