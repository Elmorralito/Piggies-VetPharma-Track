# Ops and Management Dashboard — User Manual Drafts (EN + es_LATAM)

Companion to [ops-dashboard-strategy.md](ops-dashboard-strategy.md). This file holds the full user-manual content for every help page the feature touches, in both locales. Each `###` heading under a page is one help section. Its anchor id is in backticks and must be added to `HELP_ANCHORS` in `modules/frontend/src/lib/modules.ts`.

Rules for moving this content into `modules/frontend/src/content/help/{en_US,es_LATAM}.ts`:

- Move a section only in the same change that ships the UI it describes. The help center must never describe screens that do not exist.
- Keep the block kinds from `src/content/help/types.ts`: `p`, `steps`, `list`, `fields`, `statuses`, `errors`, `note` (`note` | `warn` | `tip`), and `subheading`. Each section below names its block kinds.
- On-screen labels are in backticks, exactly as they appear in `src/i18n/messages/*`.
- `es_LATAM` uses `tú`, "periodo", "sitio", "galpón" for barn (used throughout the current `es_LATAM` UI and help), "Sobre/Bajo la banda", and "ventana de alertas".
- Sections marked **access** carry a `HelpSection.access` gate, so readers without the capability do not see them.

**Status (Phase 1 + 2 API done; Phase 3 UI in progress).** The Insights read API is shipped (#147): `/v1/insights/{overview,purchasing,stock,waste,expiry}` with shared dimensions including optional `currency`, plus settings/overrides, scope admin, and the tracking horizon (`/v1/consumption-tracking` + `/summary`). Money is never summed across currencies; PPV is same-currency only; price trend and best price keep `currency` and unit of measure apart. Supplier lead time, fill rate, and order fragmentation are not on the purchasing API yet (strategy §4.2 → Phase 3). Workbench routes under `/insights/**` exist, but help copy must not move into `content/help/*.ts` until each screen's filter bar and labels match this draft. Two API facts the manual relies on: single-site approvers now see only the sites their grants reach on the balance screen (see the release note in strategy §10.4), and the balance-band settings keep their organization value in the tenant settings, with overrides only for a site, category, or product.

---

## Page `insights` (new)

### EN

**Title:** Insights
**Summary:** Management view of what the operation buys, holds, uses, wastes, and lets expire, in quantity and money, for any slice of the organization: site, barn, production stage, product category, product, or supplier.
**Audience:** Directors and managers with the `insights.view` permission. Money columns also need `insights.cost.view`. Organization administrators configure everything here.
**Related:** `dashboard`, `procurement`, `suppliers`, `ledger`, `replenishment`, `compliance`, `admin`
**Terms:** `insights`, `data-scope`, `committed-spend`, `received-spend`, `consumed-cost`, `lot-cost`, `excess-stock`, `days-of-cover`, `waste-rate`, `ppv`, `supplier-lead-time`, `fill-rate`, `expiry-bucket`, `provenance`, `saved-view`, `moving-average-band`

#### `overview` — What Insights is for (p, list)

Insights helps you find where purchasing and stock decisions cost the operation money. It answers five questions:

- **Where does the money go?** Spend committed on purchase orders, spend actually received, and the cost of what each site, barn, or stage consumed.
- **Where are we overbought?** Products whose stock lasts longer than the limit your organization set, and the money tied up beyond need.
- **Where are we short?** Products about to run out, or already out while still in use.
- **What do we lose?** Waste and adjustments in money, by reason, and stock that is about to expire.
- **Are we buying well?** Paid price against agreed price, price trends, the cheapest supplier per product, supplier delivery times, and how completely suppliers deliver.

Every figure is calculated when you open the page, from the ledger, purchase orders, receipts, and lots. Nothing is typed in or stored as a total, so the numbers always match the underlying movements.

#### `before` — Before you start (list, note)

- You need the `insights.view` permission, through the `director` role or a custom role. Organization administrators always have it.
- Money (spend, cost, value) needs `insights.cost.view` as well. Without it you see the same pages in quantities only.
- Your administrator decides which part of the organization you see (see `Your scope`). If a page is empty with `Nothing in your scope`, ask them to review your scope.
- Costs come from receipts. A product received through Procurement has a cost. Consumption, waste, and adjustments take the cost of the lot they came from.
- note (tip): Open `Insights` from the sidebar. If your organization set Insights as your landing page, you arrive here after signing in.

#### `access` — Your scope (p, list, note)

The line under the page title reads, for example, `Viewing: Site North · Barns 1–2 · Medical products · Prices in USD`. That is your **scope**, the part of the organization you are allowed to see.

- **Whole organization:** set by an organization administrator for directors who oversee every farm. New sites are included automatically.
- **From your site roles** (default): the sites where you hold a role with Insights access.
- **Restricted:** narrower rules on top of that, by site, barn, production stage, product category, product, or supplier. Rules of the same kind add up (Site North **or** Site South). Rules of different kinds combine (those sites **and** medical products only).
- Filters on the page can only narrow your scope, never widen it. Choosing a site outside your scope shows `You do not have access to this site`.
- note (note): Scope is checked on the server every time a page loads. Changing it takes effect on your next page load. You do not need to sign out.

#### `filters` — Filters, grouping, and time (fields, list, note)

fields:

- `Site` (optional): one or more sites.
- `Barn` (optional): one or more barns. Some purchasing figures exist only per site. At barn level they show `Site only`.
- `Stage` (optional): production stage (gilt intake, farrow, wean, grow-finish, load) taken from the location.
- `Category` (optional): product class, for example medical products, feed ingredients, or supplies.
- `Product` (optional): one or more catalog items.
- `Supplier` (optional): one or more suppliers.
- `Group by` (required): the dimension used for rows and charts.
- `Range` (required): last 1, 3, 6, or 12 months, or `Dates` for a custom range. The default is set by your organization.
- `Bucket` (required): day, week, month, quarter, or year for trends.
- `Currency` (only with several currencies): show one currency, or one subtotal per currency.

list:

- Every filter is part of the page address. Bookmark it, share it, or use Back to return to the same view.
- Dates follow each site's own time zone. A day at a site in Bogotá and a day at a site in Mexico City are each that site's local day.
- The longest range you can request is set by your organization (default two years). Longer ranges show `Range too large`.
- note (warn): Amounts in different currencies are never added together. With more than one currency in scope you see one subtotal per currency.

#### `overview-page` — Overview page (p, list)

The first row holds up to five cards that your administrator chose. Each card shows the figure, the unit or currency, the period, the change against the previous equal period, and where its threshold comes from.

- `Received spend`: what was paid on receipts in the range.
- `Consumed cost`: what was used, valued at the cost of the lots it came from.
- `Excess value`: money tied up in stock beyond the cover limit. Opens the overbought list.
- `Waste`: waste cost and waste rate against your target.
- `Expiring soon`: value expiring within the first expiry window (only when Compliance is on).

Under the cards: spend by the chosen group, the top overbought products, the top waste sources, and the next expiries. Every row opens the page that explains it or the screen where you can act.

#### `purchasing` — Purchasing (subheading, fields, list, note)

subheading: Spend

- `Committed`: quantity × agreed price on confirmed purchase-order lines, dated by confirmation. Cancelled orders and lines are excluded.
- `Received`: quantity × actual price on receipts, dated by receipt.
- The gap between the two is what is still on order, or what arrived at a different price.

subheading: Price

- `Price variance`: (paid price − agreed price) × received quantity, for receipts in the same currency as their line. Lines within your tolerance (default 2%) are not flagged.
- `Price trend`: the average paid price per unit for each bucket, weighted by quantity, per supplier.
- `Best price`: the lowest average price paid for the product in the range, and the supplier.
- Prices compare only like units. If one supplier sells per bottle and another per box, they show separately.

subheading: Suppliers

- `Lead time`: days from order confirmation to first receipt (median and slowest 10%), compared with the stock policy lead time. Lines not yet received are left out.
- `Fill rate`: received ÷ ordered, for orders confirmed long enough ago (default 14 days). Over-receipts count as 100% and are listed separately.
- `Order frequency`: orders per product per month and average line value. Many small orders for the same product may be worth consolidating.

note (tip): Use `Group by: Supplier` with one product selected to compare suppliers side by side.

#### `stock` — Stock and cover (fields, list, note)

fields:

- `On hand`: the current stock in scope, summed from the ledger.
- `Value on hand`: each lot's stock × that lot's cost.
- `Daily use`: average daily consumption over the basis your organization chose (default the last 30 days).
- `Days of cover`: on hand ÷ daily use. `No recent use` means nothing was consumed in the basis.
- `At risk`: cover below the minimum (default 14 days, or the stock-policy lead time plus safety stock when one exists).
- `Excess`: cover above the maximum (default 90 days). `Excess value` is the stock beyond that limit × average lot cost.
- `Bought vs used`: received ÷ consumed in the range. Above 1 means stock is building up.
- `Out of stock`: nothing on hand while there was use in the basis.

list:

- Every threshold shows its origin, for example `Max 60 days · set for Vaccines`.
- To try a different limit without changing anything for others, open `Scenario` and enter other days. The page labels the result `Scenario`. Only people who can configure Insights see `Save as default`.
- At barn level, stock moved between barns of the same site counts as arriving at the receiving barn. At site level, only stock arriving from another site counts.

note (note): Daily use is a trailing average, not a forecast. Check the band on `Balance` when use is seasonal or changes with herd size.

#### `waste` — Waste and adjustments (fields, list)

fields:

- `Waste cost`: waste quantity × lot cost.
- `Waste rate`: waste cost ÷ (consumed cost + waste cost). Hidden when the cost base is below your organization's minimum, so small numbers do not mislead.
- `Reason`: the reason recorded with the waste.
- `Adjustment value`: approved count adjustments × lot cost. Corrections of mistaken entries are excluded because they cancel out.

list:

- Group by `Reason` to see why money is lost. Group by `Barn` or `Stage` to see where.
- A waste rate above target (default 3%) appears as an alert with a link to the waste entries in Ledger.

#### `expiry` — Expiry exposure (statuses, list, note) — access: `compliance_module_enabled`

statuses:

- `Expired`: past its expiry date with stock still on hand. Remove it from use and follow your disposal procedure.
- `Within {n} days`: one row per window your organization set (default 30, 60, and 90 days).
- `No expiry recorded`: lots received without an expiry date (common for feed). Shown so nothing is hidden.

list:

- Values are each lot's stock × its cost.
- Windows can differ by product category or product, for example shorter windows for vaccines.
- Act from each row: transfer to a site that uses it faster, consume it first, or arrange a return with the supplier.

note (note): Medical products always have an expiry date, because it is required when they are received.

#### `balance` — Balance (p, fields, list, note)

`Balance` compares, for each product and site (or barn), how much was ordered, received, and consumed in the period against the moving average of earlier periods.

fields:

- `Purchase orders` (ordered): quantity on confirmed purchase-order lines, dated by confirmation. Always per site.
- `Received`: supplier receipts plus transfers in from other sites (from other barns at barn level).
- `Consumed`: quantity consumed in the period.
- `Avg · Band`: under each figure, the moving average of earlier periods and the allowed band.

list:

- The band comes from your organization's window, for example `3-period monthly moving average · band ±25%`. Some products or categories may have their own band. The provenance shows `set for …`.
- `Period: Current (in progress)` shows above-band alerts only. Switch to `Last complete` to review below-band alerts.
- The old address `/counts` opens this page.

note (tip): Click a row to chart it. Use `Window` to show more history than the alert window.

#### `statuses` — Statuses and alerts (statuses, note)

statuses:

- `Above band`: higher than the upper edge of the band. Check for duplicate orders or receipts, or unusually high use.
- `Below band`: lower than the band in a closed period. Check for missed receipts, unrecorded use, or supply problems.
- `Within band`: normal.
- `Not enough history`: too few closed periods to compute an average.
- `Excess`: cover above the maximum.
- `At risk`: cover below the minimum.
- `Out of stock`: nothing on hand with recent use.
- `Price above agreed`: paid more than the agreed price beyond tolerance.
- `Slow delivery`: lead time above the policy plus tolerance.
- `Waste above target`: waste rate above target.
- `Expiring`: stock expiring within a window.

note (note): Alerts are recalculated every time you open the page. They are never stored, so they disappear as soon as the situation is fixed.

#### `actions` — Acting on an alert (steps, list)

steps:

1. Read the guidance under the alert. It says what is unusual and what to check.
2. Choose the first action button. It opens the right screen already filtered to that product, site, and period.
3. Take the action there: adjust or pause an order, transfer stock, record missing use, or contact the supplier.
4. Return with Back. Your filters are as you left them.

list:

- If a module is switched off for your organization, the action shows why instead of a link.
- Actions follow your normal permissions. Opening Procurement does not let you approve if you are not an approver.

#### `saved-views` — Saved views (steps, list)

steps:

1. Set filters, grouping, and range.
2. Choose `Save view`, give it a name, and optionally mark it `Default` to open it automatically.
3. Open saved views from `Views` at the top of any Insights page.

list:

- Views store filters only. Figures are always recalculated.
- People who can configure Insights can share a view with the whole organization. A shared view still shows each person only their own scope.

#### `settings` — Who configures what (list, note)

- Organization administrators and holders of `insights.configure` set defaults: range, bucket, KPI cards, thresholds, and landing pages. See Admin → `Insights`.
- Holders of `insights.scope.assign` set scope rules for others. Only organization administrators can give someone the whole organization.
- Thresholds can be set for the organization, then narrowed for a site, a product category, or a product. The narrowest one wins.
- note (tip): If you cannot configure, every threshold still shows where it comes from, so you know whom to ask.

#### `errors` — Messages and how to fix them (errors)

| Code / message                                                     | Meaning                                                           | Fix                                                            |
| ------------------------------------------------------------------ | ----------------------------------------------------------------- | -------------------------------------------------------------- |
| `Nothing in your scope`                                            | Your scope matches no data, or no activity happened in the range. | Widen the range, or ask an administrator to review your scope. |
| `INSIGHTS_SCOPE_FORBIDDEN` — `You do not have access to this site` | A filter points outside your scope.                               | Remove that filter, or ask for access.                         |
| `INSIGHTS_COST_FORBIDDEN`                                          | The page needs money permission.                                  | Ask for `insights.cost.view`, or use the quantity view.        |
| `INSIGHTS_RANGE_TOO_LARGE` — `Range too large`                     | The range is longer than allowed, or too heavy to calculate.      | Shorten the range or add filters.                              |
| `MODULE_DISABLED`                                                  | Insights (or Compliance for expiry) is switched off.              | Ask an organization administrator.                             |
| `Several currencies`                                               | The scope mixes currencies.                                       | Choose one in `Currency`, or read each subtotal.               |

#### `faq` — Frequently asked questions (subheading, p)

- **Why does consumed cost differ from received spend?** Received spend is what you paid in the range. Consumed cost is the value of what you used, which may come from lots bought earlier.
- **Why is ordered empty at barn level?** Purchase orders are placed per site, not per barn.
- **Why does a product show excess but no Balance alert?** Excess looks at stock against use. The band looks at this period against earlier periods. A steady overbuy can stay within its band.
- **Can I change a threshold just to try it?** Yes. Use `Scenario`. It changes only your current view.
- **The cost of a product looks wrong.** Open the lot in Ledger. Its cost is the actual price recorded at receipt. If the receipt was wrong, correct it there and Insights follows.

### es_LATAM

**Título:** Análisis
**Resumen:** Vista de gestión de lo que la operación compra, tiene, usa, desperdicia y deja vencer, en cantidad y en dinero, para cualquier parte de la organización: sitio, galpón, etapa productiva, categoría, producto o proveedor.
**Audiencia:** Directores y gerentes con el permiso `insights.view`. Las columnas de dinero también requieren `insights.cost.view`. Los administradores configuran todo aquí.

#### `overview` — Para qué sirve Análisis

Análisis te ayuda a encontrar dónde las decisiones de compra y de existencias le cuestan dinero a la operación. Responde cinco preguntas:

- **¿A dónde va el dinero?** Gasto comprometido en órdenes de compra, gasto efectivamente recibido y costo de lo que consumió cada sitio, galpón o etapa.
- **¿Dónde compramos de más?** Productos cuyas existencias duran más que el límite que fijó tu organización, y el dinero inmovilizado de más.
- **¿Dónde nos falta?** Productos a punto de agotarse, o agotados mientras se siguen usando.
- **¿Qué perdemos?** Desperdicios y ajustes en dinero, por motivo, y existencias a punto de vencer.
- **¿Compramos bien?** Precio pagado frente al acordado, tendencia de precios, proveedor más barato por producto, tiempos de entrega y qué tan completas son las entregas.

Cada cifra se calcula al abrir la página, a partir del libro de movimientos, las órdenes de compra, las recepciones y los lotes. Nada se digita ni se guarda como total, así que las cifras siempre coinciden con los movimientos.

#### `before` — Antes de empezar

- Necesitas el permiso `insights.view`, mediante el rol `director` o un rol personalizado. Los administradores siempre lo tienen.
- El dinero (gasto, costo, valor) también requiere `insights.cost.view`. Sin él ves las mismas páginas solo en cantidades.
- Tu administrador decide qué parte de la organización ves (ver `Tu alcance`). Si una página aparece vacía con `Nada en tu alcance`, pídele que revise tu alcance.
- Los costos vienen de las recepciones. Un producto recibido por Compras tiene costo. Los consumos, desperdicios y ajustes toman el costo del lote del que salieron.
- nota (consejo): Abre `Análisis` desde el menú lateral. Si tu organización lo definió como tu página de inicio, llegas aquí al iniciar sesión.

#### `access` — Tu alcance

La línea bajo el título dice, por ejemplo, `Viendo: Sitio Norte · Galpones 1–2 · Productos médicos · Precios en USD`. Ese es tu **alcance**, la parte de la organización que puedes ver.

- **Toda la organización:** la asigna un administrador a directores que supervisan todas las granjas. Los sitios nuevos se incluyen automáticamente.
- **Según tus roles por sitio** (predeterminado): los sitios donde tienes un rol con acceso a Análisis.
- **Restringido:** reglas más estrechas sobre lo anterior, por sitio, galpón, etapa, categoría, producto o proveedor. Las reglas del mismo tipo se suman (Sitio Norte **o** Sitio Sur). Las de tipos distintos se combinan (esos sitios **y** solo productos médicos).
- Los filtros de la página solo pueden reducir tu alcance, nunca ampliarlo. Elegir un sitio fuera de tu alcance muestra `No tienes acceso a este sitio`.
- nota: El alcance se verifica en el servidor cada vez que carga la página. Un cambio aplica en la siguiente carga, sin cerrar sesión.

#### `filters` — Filtros, agrupación y tiempo

campos:

- `Sitio` (opcional): uno o varios sitios.
- `Galpón` (opcional): uno o varios galpones. Algunas cifras de compras existen solo por sitio. A nivel de galpón muestran `Solo por sitio`.
- `Etapa` (opcional): etapa productiva (ingreso de primerizas, maternidad, destete, ceba, despacho) tomada de la ubicación.
- `Categoría` (opcional): clase de producto, por ejemplo productos médicos, ingredientes de alimento o insumos.
- `Producto` (opcional): uno o varios ítems del catálogo.
- `Proveedor` (opcional): uno o varios proveedores.
- `Agrupar por` (obligatorio): la dimensión de filas y gráficos.
- `Rango` (obligatorio): últimos 1, 3, 6 o 12 meses, o `Fechas` para un rango propio. El predeterminado lo fija tu organización.
- `Intervalo` (obligatorio): día, semana, mes, trimestre o año para las tendencias.
- `Moneda` (solo con varias monedas): una moneda, o un subtotal por moneda.

lista:

- Todos los filtros quedan en la dirección de la página. Guárdala, compártela o usa Atrás para volver a la misma vista.
- Las fechas siguen la zona horaria de cada sitio.
- El rango más largo lo fija tu organización (dos años por defecto). Rangos más largos muestran `Rango demasiado grande`.
- nota (advertencia): Nunca se suman montos de monedas distintas. Con más de una moneda ves un subtotal por moneda.

#### `overview-page` — Página de resumen

La primera fila tiene hasta cinco tarjetas elegidas por tu administrador. Cada una muestra la cifra, la unidad o moneda, el periodo, el cambio frente al periodo anterior equivalente y de dónde viene su umbral.

- `Gasto recibido`: lo pagado en recepciones del rango.
- `Costo consumido`: lo usado, valorado al costo de sus lotes.
- `Valor en exceso`: dinero inmovilizado por encima del límite de cobertura. Abre la lista de sobrecompras.
- `Desperdicio`: costo y tasa de desperdicio frente a tu meta.
- `Por vencer`: valor que vence dentro de la primera ventana (solo con Cumplimiento activo).

Debajo: gasto por la agrupación elegida, los productos con más sobrecompra, las principales fuentes de desperdicio y los próximos vencimientos. Cada fila abre la página que la explica o la pantalla donde puedes actuar.

#### `purchasing` — Compras

subtítulo: Gasto

- `Comprometido`: cantidad × precio acordado en líneas de órdenes confirmadas, por fecha de confirmación. Se excluyen órdenes y líneas canceladas.
- `Recibido`: cantidad × precio real en recepciones, por fecha de recepción.
- La diferencia es lo que sigue pedido o lo que llegó a otro precio.

subtítulo: Precio

- `Variación de precio`: (precio pagado − precio acordado) × cantidad recibida, en recepciones con la misma moneda de su línea. Las que están dentro de tu tolerancia (2% por defecto) no se marcan.
- `Tendencia de precio`: precio promedio pagado por unidad en cada intervalo, ponderado por cantidad, por proveedor.
- `Mejor precio`: el menor precio promedio pagado por el producto en el rango, y su proveedor.
- Solo se comparan unidades iguales. Si un proveedor vende por frasco y otro por caja, se muestran por separado.

subtítulo: Proveedores

- `Tiempo de entrega`: días desde la confirmación hasta la primera recepción (mediana y el 10% más lento), frente al tiempo de la política de existencias. Las líneas sin recibir se excluyen.
- `Cumplimiento`: recibido ÷ pedido, en órdenes confirmadas hace suficiente tiempo (14 días por defecto). Las sobrerrecepciones cuentan como 100% y se listan aparte.
- `Frecuencia de pedidos`: órdenes por producto al mes y valor promedio por línea. Muchos pedidos pequeños del mismo producto pueden consolidarse.

nota (consejo): Usa `Agrupar por: Proveedor` con un producto seleccionado para comparar proveedores.

#### `stock` — Existencias y cobertura

campos:

- `Existencias`: lo disponible en tu alcance, sumado del libro de movimientos.
- `Valor en existencias`: existencias de cada lote × su costo.
- `Uso diario`: consumo diario promedio según la base que eligió tu organización (últimos 30 días por defecto).
- `Días de cobertura`: existencias ÷ uso diario. `Sin uso reciente` significa que no hubo consumo en la base.
- `En riesgo`: cobertura bajo el mínimo (14 días por defecto, o el tiempo de entrega más el stock de seguridad de la política si existe).
- `Exceso`: cobertura sobre el máximo (90 días por defecto). `Valor en exceso` es lo que sobra × costo promedio del lote.
- `Comprado vs usado`: recibido ÷ consumido en el rango. Mayor que 1 significa que las existencias crecen.
- `Agotado`: sin existencias pero con uso en la base.

lista:

- Cada umbral muestra su origen, por ejemplo `Máx. 60 días · definido para Vacunas`.
- Para probar otro límite sin cambiar nada para los demás, abre `Escenario` e ingresa otros días. El resultado aparece marcado como `Escenario`. Solo quien puede configurar Análisis ve `Guardar como predeterminado`.
- A nivel de galpón, lo movido entre galpones del mismo sitio cuenta como entrada al galpón que recibe. A nivel de sitio solo cuenta lo que llega de otro sitio.

nota: El uso diario es un promedio de lo ocurrido, no un pronóstico. Revisa la banda en `Balance` cuando el uso es estacional o cambia con el tamaño del hato.

#### `waste` — Desperdicios y ajustes

campos:

- `Costo de desperdicio`: cantidad desperdiciada × costo del lote.
- `Tasa de desperdicio`: costo de desperdicio ÷ (costo consumido + costo de desperdicio). Se oculta cuando la base es menor al mínimo de tu organización, para que cifras pequeñas no confundan.
- `Motivo`: el motivo registrado con el desperdicio.
- `Valor de ajustes`: ajustes de conteo aprobados × costo del lote. Las correcciones de registros equivocados se excluyen porque se anulan.

lista:

- Agrupa por `Motivo` para ver por qué se pierde dinero. Por `Galpón` o `Etapa` para ver dónde.
- Una tasa sobre la meta (3% por defecto) aparece como alerta con enlace a los desperdicios en el Libro.

#### `expiry` — Exposición a vencimientos (requiere Cumplimiento)

estados:

- `Vencido`: pasó su fecha de vencimiento y aún hay existencias. Retíralo del uso y sigue tu procedimiento de disposición.
- `En {n} días o menos`: una fila por ventana definida por tu organización (30, 60 y 90 días por defecto).
- `Sin vencimiento registrado`: lotes recibidos sin fecha (común en alimento). Se muestran para no ocultar nada.

lista:

- Los valores son existencias de cada lote × su costo.
- Las ventanas pueden variar por categoría o producto, por ejemplo más cortas para vacunas.
- Actúa desde cada fila: transfiere a un sitio que lo use más rápido, consúmelo primero o gestiona una devolución con el proveedor.

nota: Los productos médicos siempre tienen fecha de vencimiento, porque es obligatoria al recibirlos.

#### `balance` — Balance

`Balance` compara, por producto y sitio (o galpón), lo pedido, recibido y consumido en el periodo frente al promedio móvil de periodos anteriores.

campos:

- `Órdenes de compra` (pedido): cantidad en líneas confirmadas, por fecha de confirmación. Siempre por sitio.
- `Recibido`: recepciones de proveedor más transferencias desde otros sitios (desde otros galpones a nivel de galpón).
- `Consumido`: cantidad consumida en el periodo.
- `Prom. · Banda`: bajo cada cifra, el promedio móvil de periodos anteriores y la banda permitida.

lista:

- La banda viene de la ventana de alertas de tu organización, por ejemplo `Promedio móvil mensual de 3 periodos · banda ±25%`. Algunos productos o categorías pueden tener su propia banda. El origen muestra `definido para …`.
- `Periodo: Actual (en curso)` muestra solo alertas sobre la banda. Cambia a `Último cerrado` para revisar las alertas bajo la banda.
- La dirección antigua `/counts` abre esta página.

nota (consejo): Haz clic en una fila para graficarla. Usa `Ventana` para ver más historial que la ventana de alertas.

#### `statuses` — Estados y alertas

- `Sobre la banda`: supera el borde superior. Revisa órdenes o recepciones duplicadas, o un uso inusualmente alto.
- `Bajo la banda`: por debajo de la banda en un periodo cerrado. Revisa recepciones faltantes, consumos sin registrar o problemas de suministro.
- `Dentro de la banda`: normal.
- `Historial insuficiente`: muy pocos periodos cerrados para calcular un promedio.
- `Exceso`: cobertura sobre el máximo.
- `En riesgo`: cobertura bajo el mínimo.
- `Agotado`: sin existencias con uso reciente.
- `Precio sobre lo acordado`: se pagó más que el precio acordado, fuera de la tolerancia.
- `Entrega lenta`: tiempo de entrega sobre la política más la tolerancia.
- `Desperdicio sobre la meta`: tasa de desperdicio sobre la meta.
- `Por vencer`: existencias que vencen dentro de una ventana.

nota: Las alertas se recalculan cada vez que abres la página. No se guardan, así que desaparecen en cuanto se corrige la situación.

#### `actions` — Actuar sobre una alerta

pasos:

1. Lee la guía bajo la alerta. Dice qué es inusual y qué revisar.
2. Elige el primer botón de acción. Abre la pantalla correcta ya filtrada por ese producto, sitio y periodo.
3. Actúa ahí: ajusta o pausa una orden, transfiere existencias, registra el uso faltante o contacta al proveedor.
4. Vuelve con Atrás. Tus filtros siguen como los dejaste.

lista:

- Si un módulo está apagado en tu organización, la acción explica por qué en lugar de mostrar un enlace.
- Las acciones respetan tus permisos. Abrir Compras no te deja aprobar si no eres aprobador.

#### `saved-views` — Vistas guardadas

pasos:

1. Define filtros, agrupación y rango.
2. Elige `Guardar vista`, ponle nombre y, si quieres, márcala como `Predeterminada` para abrirla automáticamente.
3. Abre tus vistas desde `Vistas`, arriba en cualquier página de Análisis.

lista:

- Las vistas guardan solo filtros. Las cifras siempre se recalculan.
- Quien puede configurar Análisis puede compartir una vista con toda la organización. Una vista compartida muestra a cada persona solo su propio alcance.

#### `settings` — Quién configura qué

- Los administradores y quienes tienen `insights.configure` fijan los valores predeterminados: rango, intervalo, tarjetas, umbrales y páginas de inicio. Ver Administración → `Análisis`.
- Quienes tienen `insights.scope.assign` definen el alcance de otros. Solo los administradores pueden dar acceso a toda la organización.
- Los umbrales se fijan para la organización y luego se pueden ajustar para un sitio, una categoría o un producto. Gana el más específico.
- nota (consejo): Aunque no puedas configurar, cada umbral muestra de dónde viene, para que sepas a quién preguntar.

#### `errors` — Mensajes y cómo resolverlos

| Código / mensaje                                             | Significado                                                 | Solución                                                         |
| ------------------------------------------------------------ | ----------------------------------------------------------- | ---------------------------------------------------------------- |
| `Nada en tu alcance`                                         | Tu alcance no tiene datos, o no hubo actividad en el rango. | Amplía el rango o pide a un administrador que revise tu alcance. |
| `INSIGHTS_SCOPE_FORBIDDEN` — `No tienes acceso a este sitio` | Un filtro apunta fuera de tu alcance.                       | Quita ese filtro o solicita acceso.                              |
| `INSIGHTS_COST_FORBIDDEN`                                    | La página requiere permiso de dinero.                       | Solicita `insights.cost.view` o usa la vista en cantidades.      |
| `INSIGHTS_RANGE_TOO_LARGE` — `Rango demasiado grande`        | El rango supera lo permitido o es muy pesado de calcular.   | Acorta el rango o agrega filtros.                                |
| `MODULE_DISABLED`                                            | Análisis (o Cumplimiento, para vencimientos) está apagado.  | Consulta con un administrador.                                   |
| `Varias monedas`                                             | El alcance mezcla monedas.                                  | Elige una en `Moneda` o lee cada subtotal.                       |

#### `faq` — Preguntas frecuentes

- **¿Por qué el costo consumido es distinto del gasto recibido?** El gasto recibido es lo que pagaste en el rango. El costo consumido es el valor de lo que usaste, que puede venir de lotes comprados antes.
- **¿Por qué no hay pedido a nivel de galpón?** Las órdenes de compra se hacen por sitio, no por galpón.
- **¿Por qué un producto aparece en exceso sin alerta en Balance?** El exceso mira existencias frente al uso. La banda compara este periodo con los anteriores. Una sobrecompra constante puede quedar dentro de su banda.
- **¿Puedo cambiar un umbral solo para probar?** Sí, con `Escenario`. Solo cambia tu vista actual.
- **El costo de un producto se ve mal.** Abre el lote en el Libro. Su costo es el precio real registrado al recibirlo. Si la recepción estaba mal, corrígela ahí y Análisis se actualiza.

---

## Page `dashboard` (updated)

New anchors: `overview`, `before`, `kpis`, `triage`, `situation`, `working-stock`, `balance-window`, `statuses`, `faq`. The existing `balance`, `filters`, and `chart` anchors are kept as short pointers to `insights#balance`, so old links keep working.

### EN

**Summary:** Your operational home: alerts that need attention today, stock by site and barn, and on-hand at your working location.
**Audience:** Everyone sees working stock and the stock situation for their sites. Alerts are for inventory managers, approvers, and organization administrators.

#### `overview` — What the Dashboard shows (list)

- **Cards:** alerts above band this period, alerts below band last period, products out of stock, and replenishment requests waiting (when Replenishment is on). Your administrator can change the cards.
- **Alerts:** one row per product, site, and measure that is outside its usual range, with what to check and a button to act.
- **Stock situation:** on-hand by site, or by barn when you choose, with days of cover.
- **Working stock:** what is at your working location right now.
- For costs, trends, and purchasing analysis, open `Insights` (if you have access).

#### `before` — Before you start (list)

- Working stock appears after you choose a working location in the header.
- Alerts need the `inventory_manager` or `approver` role at a site, or organization administrator. Without them you see `Alerts are for inventory managers and approvers.`
- You see only the sites (and barns) your organization allows you to see.

#### `kpis` — The cards (fields, note)

fields:

- `Above band`: measures higher than usual in the current period.
- `Below band (last period)`: measures lower than usual in the last closed period.
- `Out of stock`: products with no stock and recent use.
- `Waiting approval`: replenishment requests in draft (Replenishment on).
- `No baseline yet`: rows without enough history (administrators see how to shorten the window).

note (tip): Select the ⓘ next to any card to read its definition. It matches this manual.

#### `triage` — Working the alert list (steps, list)

steps:

1. Start at the top. Above-band alerts come first, then the furthest outside their band.
2. Read the guidance under the alert.
3. Select the action button. The target screen opens filtered to that product and site.
4. Use Back to return. Your filters stay.

list:

- Filter by site, measure, or status. The filters are kept in the address.
- `Open in Balance` shows the chart and history for that row.

#### `situation` — Stock situation (fields, list)

fields:

- `On hand`: stock at the site or barn, summed from the ledger.
- `Days of cover`: on hand ÷ average daily use (basis set by your organization).
- `Last movement`: when stock last moved there.

list:

- Switch `By site` / `By barn`.
- A product held in two units shows one line per unit. Units are never mixed.
- Select a row to open its bin contents, or open `Insights → Stock` for value and excess.

#### `working-stock` — Working stock panel (list, note)

Unchanged from the current manual.

#### `balance-window` — Balance window (p, list, note)

The summary above the alerts reads, for example, `3-period monthly moving average · band ±25%`. That is your organization's **balance window**.

- Organization administrators see `Configure window`, which opens Admin → `Balance window`.
- Everyone else sees `Set by your organization administrator`.
- Some products or categories may have their own band. Their alerts show `set for …`.
- note (note): Changing the window changes alerts for everyone in the organization.

#### `statuses` — Statuses (statuses, note)

Same four band statuses as `insights#statuses`, plus `Out of stock`.

#### `faq` — Frequently asked questions

- **Where did the Balance table go?** It moved to `Insights → Balance` (or opens from `Open in Balance`). The old address `/counts` still works.
- **I see fewer sites than before.** Alerts now follow your site access exactly. Ask an administrator if a site is missing.

### es_LATAM

**Resumen:** Tu inicio operativo: alertas que requieren atención hoy, existencias por sitio y galpón, y lo disponible en tu ubicación de trabajo.
**Audiencia:** Todos ven las existencias de trabajo y la situación de sus sitios. Las alertas son para gestores de inventario, aprobadores y administradores.

#### `overview` — Qué muestra el Panel

- **Tarjetas:** alertas sobre la banda este periodo, bajo la banda el periodo pasado, productos agotados y solicitudes de reposición en espera (con Reposición activa). Tu administrador puede cambiar las tarjetas.
- **Alertas:** una fila por producto, sitio y medida fuera de su rango habitual, con qué revisar y un botón para actuar.
- **Situación de existencias:** lo disponible por sitio, o por galpón si lo eliges, con días de cobertura.
- **Existencias de trabajo:** lo que hay ahora en tu ubicación de trabajo.
- Para costos, tendencias y análisis de compras, abre `Análisis` (si tienes acceso).

#### `before` — Antes de empezar

- Las existencias de trabajo aparecen al elegir una ubicación de trabajo en el encabezado.
- Las alertas requieren el rol `inventory_manager` o `approver` en un sitio, o ser administrador. Sin eso ves `Las alertas son para gestores de inventario y aprobadores.`
- Solo ves los sitios (y galpones) que tu organización te permite.

#### `kpis` — Las tarjetas

- `Sobre la banda`: medidas más altas de lo habitual en el periodo actual.
- `Bajo la banda (periodo pasado)`: medidas más bajas de lo habitual en el último periodo cerrado.
- `Agotados`: productos sin existencias y con uso reciente.
- `Por aprobar`: solicitudes de reposición en borrador (con Reposición activa).
- `Sin promedio aún`: filas sin historial suficiente (los administradores ven cómo acortar la ventana).
- nota (consejo): Selecciona ⓘ junto a cualquier tarjeta para leer su definición. Coincide con este manual.

#### `triage` — Trabajar la lista de alertas

pasos:

1. Empieza arriba. Primero las alertas sobre la banda, luego las más alejadas de su banda.
2. Lee la guía bajo la alerta.
3. Selecciona el botón de acción. La pantalla destino abre filtrada por ese producto y sitio.
4. Vuelve con Atrás. Tus filtros se mantienen.

lista:

- Filtra por sitio, medida o estado. Los filtros quedan en la dirección.
- `Abrir en Balance` muestra el gráfico y el historial de esa fila.

#### `situation` — Situación de existencias

- `Existencias`: lo disponible en el sitio o galpón, sumado del libro.
- `Días de cobertura`: existencias ÷ uso diario promedio (base definida por tu organización).
- `Último movimiento`: cuándo se movieron existencias ahí por última vez.
- Cambia entre `Por sitio` y `Por galpón`.
- Un producto en dos unidades muestra una línea por unidad. Nunca se mezclan unidades.
- Selecciona una fila para ver el contenido del bin, o abre `Análisis → Existencias` para valor y exceso.

#### `working-stock` — Panel de existencias de trabajo

Sin cambios respecto al manual actual.

#### `balance-window` — Ventana de alertas

El resumen sobre las alertas dice, por ejemplo, `Promedio móvil mensual de 3 periodos · banda ±25%`. Esa es la **ventana de alertas** de tu organización.

- Los administradores ven `Configurar ventana`, que abre Administración → `Ventana de alertas`.
- Los demás ven `Definida por el administrador de tu organización`.
- Algunos productos o categorías pueden tener su propia banda. Sus alertas muestran `definido para …`.
- nota: Cambiar la ventana cambia las alertas para toda la organización.

#### `statuses` — Estados

Los mismos cuatro estados de banda de `insights#statuses`, más `Agotado`.

#### `faq` — Preguntas frecuentes

- **¿Dónde quedó la tabla de Balance?** Se movió a `Análisis → Balance` (o se abre con `Abrir en Balance`). La dirección antigua `/counts` sigue funcionando.
- **Veo menos sitios que antes.** Las alertas ahora siguen exactamente tu acceso por sitio. Pide a un administrador si falta alguno.

---

## Page `admin` (new sections)

New anchors: `insights`, `insights-scope`, `balance-window` (extended), `thresholds`, `expiry`, `kpi-catalog`, `landing`, `audit`. All sections have **access** `tenant_admin` or `insights.configure`, except `insights-scope`, which needs `insights.scope.assign`.

### EN

#### `insights` — Insights settings (fields, note)

fields:

- `Insights` (on/off): shows or hides the Insights area for the whole organization.
- `Show money` (on/off): turns off every spend, cost, and value column at once, even for people with `insights.cost.view`.
- `Default range`: 1, 3, 6, or 12 months.
- `Default bucket`: day, week, month, quarter, or year.
- `Longest range allowed`: in days (default 731). Protects performance.
- `Smallest cost base for waste rate`: per currency. Below it, the rate is hidden.

note (note): Changes apply on the next page load for everyone. Each change is recorded with who made it and the values before and after.

#### `insights-scope` — Who sees what (steps, fields, list, note)

steps:

1. Open Admin → `Insights scope` and choose a person.
2. Choose a mode: `From site roles`, `Whole organization` (administrators only), or `Restricted`.
3. For `Restricted`, add rules: choose a kind (`Site`, `Barn`, `Stage`, `Category`, `Product`, `Supplier`) and one or more values.
4. Review `Preview`, which shows the scope summary and how many sites, barns, and products the person will see.
5. Select `Save`.

fields:

- `Mode` (required): how the starting scope is decided.
- `Rules` (optional): narrow the starting scope.
- `Show money` (per person, read-only): shows whether the person has `insights.cost.view`. Change it through roles.

list:

- Rules of the same kind add up. Rules of different kinds combine.
- A barn rule includes only that barn, not the whole site.
- Removing a rule is recorded. Old rules stay in the history.
- note (warn): `Whole organization` includes sites created later. Use it only for people who should see every farm.

#### `balance-window` — Balance window and overrides (fields, steps, list)

fields (organization default):

- `Granularity`: week or month.
- `Periods`: 1–24 earlier periods used for the average.
- `Tolerance`: percent or standard deviations.
- `Value`: the tolerance amount.
- `Alerting measures`: ordered, received, consumed. Turn one off to stop its alerts without hiding the figure.

steps (add an override):

1. Select `Add override`.
2. Choose where it applies: a site, a category, or a product.
3. Change only the values that differ. The rest follow the organization default.
4. Save. The override shows in alerts as `set for …`.

list:

- The narrowest override wins: product, then category, then site, then organization.
- Revoking an override returns that scope to the next level up.

#### `thresholds` — Cover, waste, price, and supplier thresholds (fields, list)

fields:

- `Daily use based on`: last N days, the balance window, or the stock policy (falls back to last N days when there is no policy).
- `Last N days`: 7–365 (default 30).
- `Minimum cover`: days (default 14). `Use policy lead time` replaces it with lead time plus safety stock when a policy exists.
- `Maximum cover`: days (default 90). Above it, stock counts as excess.
- `Waste target`: percent (default 3).
- `Price tolerance`: percent (default 2).
- `Delivery tolerance`: percent over the policy lead time (default 25).
- `Fill-rate waiting days`: days before an order counts toward fill rate (default 14).

list:

- Cover, waste target, price tolerance, and the balance window can be overridden per site, category, or product, the same way as the balance window. Expiry windows can be overridden per category or product, not per site. The waiting days, the minimum cost for the waste rate, and the cost base apply to the whole organization.
- People without configuration rights can try values with `Scenario` on Insights. Scenarios are never saved for others.

#### `expiry` — Expiry exposure (fields, note) — access also requires `compliance_module_enabled`

fields:

- `Windows`: up to five ascending day values (default 30, 60, 90).
- `Scan up to`: how far ahead the daily expiry scan looks (default the largest window).
- `Include feed`: include feed lots (often without an expiry date).
- Overrides: windows per category or product, for example vaccines 15, 30, 60.

note (note): The daily scan uses the new horizon from its next run. Earlier alerts remain in the history.

#### `kpi-catalog` — Cards on Insights and the Dashboard (steps, list)

steps:

1. Open `Cards`.
2. Choose 3 to 6 cards for Insights and for the Dashboard, in order.
3. Save.

list:

- Turning a card off hides it. It does not delete anything.
- People without money permission see the quantity version of each money card.

#### `landing` — Landing page by role (fields)

- One row per role with the page it opens after sign-in: `Dashboard` or `Insights`.
- If that page is off or the person has no access to it, they land on the Dashboard.

#### `audit` — Change history (list)

- Every settings, override, and scope change is recorded with person, time, and the values before and after.
- Saving with outdated values shows `STALE_VERSION`. Reload and apply your change again.

#### `errors` — Additional messages (errors)

| Code                       | Meaning                                                                        | Fix                                |
| -------------------------- | ------------------------------------------------------------------------------ | ---------------------------------- |
| `INVALID_INSIGHTS_SETTING` | A value is outside its allowed range, for example minimum cover above maximum. | Correct the value shown in red.    |
| `STALE_VERSION`            | Someone else saved first.                                                      | Reload and repeat.                 |
| `INSIGHTS_SCOPE_FORBIDDEN` | You tried to give a scope wider than you are allowed to give.                  | Ask an organization administrator. |

### es_LATAM

#### `insights` — Configuración de Análisis

- `Análisis` (sí/no): muestra u oculta Análisis para toda la organización.
- `Mostrar dinero` (sí/no): apaga a la vez todas las columnas de gasto, costo y valor, incluso para quien tiene `insights.cost.view`.
- `Rango predeterminado`: 1, 3, 6 o 12 meses.
- `Intervalo predeterminado`: día, semana, mes, trimestre o año.
- `Rango máximo permitido`: en días (731 por defecto). Protege el rendimiento.
- `Base mínima para la tasa de desperdicio`: por moneda. Por debajo, la tasa se oculta.
- nota: Los cambios aplican en la siguiente carga para todos. Cada cambio queda registrado con quién lo hizo y los valores antes y después.

#### `insights-scope` — Quién ve qué

pasos:

1. Abre Administración → `Alcance de Análisis` y elige una persona.
2. Elige un modo: `Según roles por sitio`, `Toda la organización` (solo administradores) o `Restringido`.
3. En `Restringido`, agrega reglas: elige un tipo (`Sitio`, `Galpón`, `Etapa`, `Categoría`, `Producto`, `Proveedor`) y uno o más valores.
4. Revisa `Vista previa`, que muestra el resumen del alcance y cuántos sitios, galpones y productos verá la persona.
5. Selecciona `Guardar`.

lista:

- Las reglas del mismo tipo se suman. Las de tipos distintos se combinan.
- Una regla de galpón incluye solo ese galpón, no todo el sitio.
- Quitar una regla queda registrado. Las reglas anteriores siguen en el historial.
- nota (advertencia): `Toda la organización` incluye sitios creados después. Úsalo solo para quien deba ver todas las granjas.

#### `balance-window` — Ventana de alertas y ajustes específicos

- Valores de la organización: `Granularidad` (semana o mes), `Periodos` (1–24), `Tolerancia` (porcentaje o desviaciones estándar), `Valor`, `Medidas con alerta` (pedido, recibido, consumido).

pasos:

1. Selecciona `Agregar ajuste`.
2. Elige dónde aplica: un sitio, una categoría o un producto.
3. Cambia solo los valores distintos. El resto sigue el valor de la organización.
4. Guarda. El ajuste aparece en las alertas como `definido para …`.

- Gana el ajuste más específico: producto, luego categoría, luego sitio, luego organización.
- Revocar un ajuste devuelve ese alcance al nivel superior.

#### `thresholds` — Umbrales de cobertura, desperdicio, precio y proveedores

- `Uso diario según`: últimos N días, la ventana de alertas o la política de existencias (usa los últimos N días si no hay política).
- `Últimos N días`: 7–365 (30 por defecto).
- `Cobertura mínima`: días (14 por defecto). `Usar tiempo de entrega de la política` lo reemplaza por tiempo de entrega más stock de seguridad cuando hay política.
- `Cobertura máxima`: días (90 por defecto). Por encima, las existencias cuentan como exceso.
- `Meta de desperdicio`: porcentaje (3 por defecto).
- `Tolerancia de precio`: porcentaje (2 por defecto).
- `Tolerancia de entrega`: porcentaje sobre el tiempo de la política (25 por defecto).
- `Días de espera para cumplimiento`: días antes de que una orden cuente para el cumplimiento (14 por defecto).
- La cobertura, la meta de merma, la tolerancia de precio y la ventana de alertas se pueden ajustar por sitio, categoría o producto. Las ventanas de vencimiento se ajustan por categoría o producto, no por sitio. Los días de espera, el costo mínimo para la tasa de merma y la base de costo aplican a toda la organización.
- Quien no puede configurar puede probar valores con `Escenario` en Análisis. Los escenarios nunca se guardan para otros.

#### `expiry` — Exposición a vencimientos (requiere Cumplimiento)

- `Ventanas`: hasta cinco valores en días, de menor a mayor (30, 60, 90 por defecto).
- `Revisar hasta`: hasta dónde mira la revisión diaria de vencimientos (por defecto, la ventana mayor).
- `Incluir alimento`: incluye lotes de alimento (a menudo sin fecha).
- Ajustes: ventanas por categoría o producto, por ejemplo vacunas 15, 30, 60.
- nota: La revisión diaria usa el nuevo horizonte desde su siguiente ejecución. Las alertas anteriores quedan en el historial.

#### `kpi-catalog` — Tarjetas en Análisis y en el Panel

pasos:

1. Abre `Tarjetas`.
2. Elige de 3 a 6 tarjetas para Análisis y para el Panel, en orden.
3. Guarda.

- Apagar una tarjeta la oculta. No borra nada.
- Quien no tiene permiso de dinero ve la versión en cantidades de cada tarjeta de dinero.

#### `landing` — Página de inicio por rol

- Una fila por rol con la página que abre al iniciar sesión: `Panel` o `Análisis`.
- Si esa página está apagada o la persona no tiene acceso, llega al Panel.

#### `audit` — Historial de cambios

- Cada cambio de configuración, ajuste o alcance queda registrado con persona, hora y valores antes y después.
- Guardar con valores desactualizados muestra `STALE_VERSION`. Recarga y aplica tu cambio de nuevo.

#### `errors` — Mensajes adicionales

| Código                     | Significado                                                                        | Solución                          |
| -------------------------- | ---------------------------------------------------------------------------------- | --------------------------------- |
| `INVALID_INSIGHTS_SETTING` | Un valor está fuera de su rango, por ejemplo cobertura mínima mayor que la máxima. | Corrige el valor marcado en rojo. |
| `STALE_VERSION`            | Alguien guardó primero.                                                            | Recarga y repite.                 |
| `INSIGHTS_SCOPE_FORBIDDEN` | Intentaste dar un alcance mayor del que puedes dar.                                | Consulta con un administrador.    |

---

## Page `getting-started` (updated sections)

### EN

#### `roles` — add a row (fields)

- `director`: sees Insights with money for the sites where the role is granted, or the whole organization if an administrator sets it. Cannot change stock, orders, or settings.

#### `permissions` — add rows (fields)

- `insights.view`: open Insights in quantities.
- `insights.cost.view`: see spend, cost, and value.
- `insights.configure`: change Insights defaults, thresholds, cards, and landing pages.
- `insights.scope.assign`: set other people's Insights scope (never wider than whole organization, which only administrators give).

### es_LATAM

#### `roles` — agregar fila

- `director`: ve Análisis con dinero en los sitios donde tiene el rol, o en toda la organización si un administrador lo define. No puede cambiar existencias, órdenes ni configuración.

#### `permissions` — agregar filas

- `insights.view`: abrir Análisis en cantidades.
- `insights.cost.view`: ver gasto, costo y valor.
- `insights.configure`: cambiar valores predeterminados, umbrales, tarjetas y páginas de inicio de Análisis.
- `insights.scope.assign`: definir el alcance de Análisis de otras personas (toda la organización solo la asignan los administradores).

---

## Page `compliance` (new section)

### EN

#### `expiry-exposure` — Expiry exposure (p, list)

With Compliance on, Insights shows the value of stock expiring within your organization's windows and the value already expired. Windows are set in Admin → `Expiry exposure`. The daily expiry scan uses the same horizon. See `insights#expiry`.

### es_LATAM

#### `expiry-exposure` — Exposición a vencimientos

Con Cumplimiento activo, Análisis muestra el valor de las existencias que vencen dentro de las ventanas de tu organización y el valor ya vencido. Las ventanas se definen en Administración → `Exposición a vencimientos`. La revisión diaria de vencimientos usa el mismo horizonte. Ver `insights#expiry`.

---

## Glossary additions (both locales)

| Id                   | EN term — definition                                                                                      | es_LATAM término — definición                                                                                             |
| -------------------- | --------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `insights`           | Insights — management view of spend, stock value, waste, excess, expiry, and supplier performance.        | Análisis — vista de gestión de gasto, valor de existencias, desperdicio, exceso, vencimientos y desempeño de proveedores. |
| `director`           | Director — role that sees Insights with money and cannot change operational data.                         | Director — rol que ve Análisis con dinero y no puede cambiar datos operativos.                                            |
| `data-scope`         | Scope — the part of the organization a person may see in Insights.                                        | Alcance — la parte de la organización que una persona puede ver en Análisis.                                              |
| `scope-rule`         | Scope rule — a site, barn, stage, category, product, or supplier limit on someone's scope.                | Regla de alcance — un límite por sitio, galpón, etapa, categoría, producto o proveedor sobre el alcance de alguien.       |
| `committed-spend`    | Committed spend — quantity × agreed price on confirmed purchase-order lines.                              | Gasto comprometido — cantidad × precio acordado en líneas de órdenes confirmadas.                                         |
| `received-spend`     | Received spend — quantity × actual price on receipts.                                                     | Gasto recibido — cantidad × precio real en recepciones.                                                                   |
| `lot-cost`           | Lot cost — the actual unit price recorded when the lot was received.                                      | Costo del lote — el precio unitario real registrado al recibir el lote.                                                   |
| `consumed-cost`      | Consumed cost — consumed quantity × lot cost.                                                             | Costo consumido — cantidad consumida × costo del lote.                                                                    |
| `days-of-cover`      | Days of cover — how many days stock lasts at the average daily use.                                       | Días de cobertura — cuántos días duran las existencias al uso diario promedio.                                            |
| `excess-stock`       | Excess — stock beyond the maximum cover. Its value is money tied up beyond need.                          | Exceso — existencias por encima de la cobertura máxima. Su valor es dinero inmovilizado de más.                           |
| `waste-rate`         | Waste rate — waste cost ÷ (consumed cost + waste cost).                                                   | Tasa de desperdicio — costo de desperdicio ÷ (costo consumido + costo de desperdicio).                                    |
| `ppv`                | Price variance — (paid price − agreed price) × received quantity.                                         | Variación de precio — (precio pagado − precio acordado) × cantidad recibida.                                              |
| `supplier-lead-time` | Lead time — days from order confirmation to first receipt.                                                | Tiempo de entrega — días desde la confirmación de la orden hasta la primera recepción.                                    |
| `fill-rate`          | Fill rate — received ÷ ordered for orders confirmed long enough ago.                                      | Cumplimiento — recibido ÷ pedido en órdenes confirmadas hace suficiente tiempo.                                           |
| `expiry-bucket`      | Expiry window — a number of days ahead used to group expiring stock.                                      | Ventana de vencimiento — número de días hacia adelante para agrupar existencias por vencer.                               |
| `provenance`         | Origin — where a threshold comes from: organization, site, category, product, or scenario.                | Origen — de dónde viene un umbral: organización, sitio, categoría, producto o escenario.                                  |
| `override`           | Override — a threshold set for a site, category, or product that replaces the organization default there. | Ajuste específico — un umbral para un sitio, categoría o producto que reemplaza ahí el valor de la organización.          |
| `saved-view`         | Saved view — a named set of Insights filters.                                                             | Vista guardada — un conjunto de filtros de Análisis con nombre.                                                           |
| `reporting-currency` | Reporting currency — optional single currency for totals, converted with dated rates (later phase).       | Moneda de reporte — moneda única opcional para totales, convertida con tasas fechadas (fase posterior).                   |

## Review log

| Pass | Focus                                                                                                                             | Result                                                                                                                                                       |
| ---- | --------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1    | Every label in this file exists in the strategy UI plan (§7, §8) and uses backticks.                                              | Aligned `Configure window` / `Configurar ventana` with the shipped string `configure`.                                                                       |
| 2    | Formulas match strategy §4.2 and §5.3 exactly.                                                                                    | Waste-rate denominator, fill-rate grace, and minimum cover with policy are consistent.                                                                       |
| 3    | `es_LATAM` register `tú`, terminology (`periodo`, `sitio`, `galpón`, `Sobre/Bajo la banda`, `ventana de alertas`).                | All occurrences checked. "galpón" is confirmed: it is the term in `i18n/messages/es_LATAM.ts` and `content/help/es_LATAM.ts`.                                |
| 4    | Domain rules: below band only on closed periods; ordered is site-only; units are never mixed; currencies are never added.         | Stated in `insights#balance`, `#filters`, `#stock`, and `#faq`, and in `dashboard#situation`.                                                                |
| 5    | Access: each section's gate matches strategy §6 (view / cost / configure / scope.assign / compliance flag).                       | `expiry` sections gated by the compliance flag. Admin sections gated by configure or scope.assign.                                                           |
| 6    | Phase 1 + 2 check against the shipped API (`/v1/insights/*`, settings catalog, scope API, tracking horizon).                      | Defaults match the catalog (14 / 90 / 30 days, 3 %, 2 %, 30-60-90). Override levels per setting corrected. Still draft: screens ship in Phase 3 and Phase 4. |
| 7    | Phase 2 gap close (#147): `currency` query param; price views by `currency` + `quantity_uom`; lead time / fill rate stay Phase 3. | Status banner and purchasing copy aligned. Help still draft until Phase 3 filter bar wires `currency` in the URL.                                            |
