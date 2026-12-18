import { MODULE_ACCESS } from "@/lib/modules";

import type { HelpContent } from "./types";

export const help_en: HelpContent = {
  modules: {
    "getting-started": {
      title: "Getting started",
      summary:
        "How to sign in, find your way around the workbench, pick a working location, search, change language, and understand which roles unlock which modules.",
      audience: "Everyone. Read this first.",
      sections: [
        {
          id: "overview",
          title: "What VetPharma Track does",
          blocks: [
            {
              kind: "p",
              text: "VetPharma Track tracks feed, medicines, vaccines, and supplies across a pig operation — from gilt intake to load-out. Every stock movement (receipt, consumption, transfer, correction) is written to an append-only ledger. On-hand quantities are always calculated from that ledger; nobody types a balance by hand.",
            },
            {
              kind: "list",
              items: [
                "Set up farms and storage in `Locations`.",
                "Register suppliers in `Suppliers`, then define products in `Catalog`.",
                "Request, order, and receive goods in `Procurement` — this is the only way stock enters a bin.",
                "Record usage in `Consume`, move whole lots in `Transfers`, and fix mistakes in `Ledger corrections`.",
                "Control reorders in `Replenishment`, veterinary authorizations in `Compliance`, and mill recipes in `Feed mill`.",
                "Watch trends and alerts on the `Dashboard`.",
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "Every module title has a round `?` button next to it. Click it to jump straight to that module's page in this manual. The sidebar entry `User manual` always brings you back to the index.",
            },
          ],
        },
        {
          id: "sign-in",
          title: "Signing in and out",
          blocks: [
            {
              kind: "p",
              text: "Sign-in is email first. You choose the organization only after your password is accepted (and an authenticator code, when your account requires one). The language control on the sign-in page works before you are signed in.",
            },
            {
              kind: "steps",
              items: [
                "Open the workbench address your administrator gave you. You land on `Sign in`.",
                "Enter your work `Email` and click `Continue`.",
                "Enter your `Password`. Press and hold the eye button (`Hold to show password`) to check what you typed; it hides again when you release. Click `Sign in`. Use `Back` to change the email.",
                "If the account requires it, enter the `Authenticator code`: the 6-digit code from your authenticator app. Click `Verify`.",
                "On `Choose an organization`, click the organization (its code is shown under the name). You enter the Dashboard, or the page you were trying to open.",
              ],
            },
            {
              kind: "p",
              text: "When this host allows them, `Continue with Google` and `Continue with GitHub` appear under `or` on the email step. They disappear once you move on to the password.",
            },
            { kind: "subheading", text: "Request access to another organization" },
            {
              kind: "p",
              text: "On `Choose an organization`, open `Request access to another organization`. Type the exact `Organization code` you were given — there is no search or suggestion — and, if you like, a `Message (optional)` of at most 500 characters. Click `Send request`. The reply is always the same: if that organization exists and accepts requests, its administrators are notified. The page never says whether the code was valid. `Hide access request` closes the form. `Log out` on this page ends sign-in without entering an organization.",
            },
            {
              kind: "note",
              tone: "note",
              text: "Some hosts show `Platform sign-in` instead of the email form. That address expects an edge sign-in session. Use `Continue to organization choice` once that session exists. There is nowhere to paste a token.",
            },
            {
              kind: "p",
              text: "Your session is kept in a secure browser cookie. When it expires, any page sends you back to `Sign in`.",
            },
            {
              kind: "p",
              text: "To sign out, click `Sign out` at the bottom of the sidebar (a door icon when the sidebar is collapsed). The app session ends. Where the sign-in provider logout is set up, that session ends too and you land on `Signed out`; use `Sign in again` to return. Otherwise you go straight back to `Sign in`.",
            },
            {
              kind: "errors",
              rows: [
                {
                  code: "INVALID_CREDENTIALS",
                  meaning: "Email or password is incorrect for this organization.",
                  fix: "Retype the password, or use `Back` if the email is wrong. If you forgot it, ask your organization administrator; the password field in `Admin console → Users` does not change your sign-in provider password.",
                },
                {
                  code: "Sign-in did not complete",
                  meaning: "Google, GitHub, or the organization step did not finish.",
                  fix: "Try again, or sign in with your password.",
                },
              ],
            },
          ],
        },
        {
          id: "account",
          title: "My account",
          blocks: [
            {
              kind: "p",
              text: "Open `My account` from the sidebar to see `Your access` (signed-in email, each role grant, and how roles work), change the display name shown in the workbench, and manage your local password when email sign-in is enabled. Every signed-in person can do this — it is not limited to organization administrators.",
            },
            {
              kind: "p",
              text: "If your account uses email/password (including Cognito password invite on LAN hosts), you can also set a new local password: enter the current password and a new one (at least 8 characters). Accounts linked with Google or GitHub show a notice instead — password changes stay with that provider (`PASSWORD_CHANGE_NOT_ALLOWED`). Organization admins and inventory managers also see `Manage role grants` from `Your access`.",
            },
            {
              kind: "p",
              text: "When your role includes `API access tokens`, `My account` also lists your personal API tokens. Create one with a name and a lifetime of 1–365 days (90 by default). Copy the secret immediately; it is shown once and is not stored. A token can do whatever your roles allow at the moment of each request, and it stops if those roles change, if your membership is deactivated, or when it expires or is revoked. Send it as `Authorization: Bearer vpt_…`.",
            },
          ],
        },
        {
          id: "layout",
          title: "The workbench layout",
          blocks: [
            {
              kind: "list",
              items: [
                "**Sidebar (left):** brand, your email, the `My account` person icon beside them, the modules you are allowed to open, the language switcher, and `Sign out`. Only modules your roles allow are shown.",
                "**Collapse button:** the three-line button at the top of the sidebar shrinks it to an icon rail. Hover an icon to see its name. The choice is remembered on this device.",
                "**Mobile:** on small screens the sidebar is hidden. Use the round menu button at the bottom-left to open it; press `Esc` or tap outside to close.",
                "**Header (top, dark):** your `Working location`, the `Change` / `Done` button, and the global search box.",
                "**Main area:** the current module. Green text confirms a successful action. A red panel explains a problem: its title is a stable message code (for example `INSUFFICIENT_STOCK`) and the text below tells you what to do. Each module guide lists its message codes.",
              ],
            },
          ],
        },
        {
          id: "working-location",
          title: "Choosing a working location",
          blocks: [
            {
              kind: "p",
              text: "Many actions happen at a specific place: consuming from a bin, receiving goods into a barn, or setting a stock policy. The `Working location` in the header tells the workbench where you are working right now.",
            },
            {
              kind: "steps",
              items: [
                "Click `Change` in the header.",
                "Pick a `Site` (farm), then a `Barn` (building).",
                "If your organization uses the pen/bin hierarchy, you may also pick a `Pen` and a `Bin` for finer control. Otherwise the barn's default storage is used automatically.",
                "Click `Done`. The breadcrumb (for example `North farm > Barn 2`) shows your selection.",
              ],
            },
            {
              kind: "list",
              items: [
                "A barn marked `(no storage)` has no storage yet. Selecting it creates the default storage for you.",
                "Inactive sites and barns are not offered.",
                "If there are no locations at all, the header shows `No locations yet.` with a `Create a site` link (you need the Locations role).",
                "The selection is kept for this browser tab session. Open a new session and you pick again.",
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "Modules that use the working location: Dashboard (working stock), Consume (the bin you draw from), Procurement (the farm an order is for, and the bin goods arrive into), Replenishment (the bin a stock policy applies to), and Transfers (the default source bin).",
            },
          ],
        },
        {
          id: "search",
          title: "Searching everything",
          blocks: [
            {
              kind: "p",
              text: "The search box in the header finds items, ledger transactions, purchase orders, purchase requests, and replenishment requests across every location you have access to. Press `/` anywhere to jump into it.",
            },
            {
              kind: "list",
              items: [
                "Free text: item code, lot code, email, PO number, or supplier.",
                "Narrow by kind with a word: `item`, `txn`, `po`, `request`, `replenishment`.",
                "Filter by person: `author:me`, `by:jordan@farm.com`, `owner:…`.", // papita: allow-secret (reviewed D7: search-syntax example in user help)
                "Filter by time: `created:>=2024-01-01`, `created_at<=2024-06-30`, `deleted:true`. Operators: `>=`, `<=`, `>`, `<`, `=`.",
                "The scope selector switches between `All my locations` and only the working location. Results from your working location rank first.",
                "Ledger results already reversed by a correction are marked `Already corrected`.",
              ],
            },
          ],
        },
        {
          id: "language",
          title: "Changing the language",
          blocks: [
            {
              kind: "p",
              text: "Use the language control at the bottom of the sidebar to switch between English and Spanish (Latin America). Your choice is saved in this browser and applies immediately, including this manual. Users who never chose a language see the organization's default language, which an organization administrator sets in `Admin console → Management & preferences`.",
            },
          ],
        },
        {
          id: "roles",
          title: "Roles: who can do what",
          blocks: [
            {
              kind: "p",
              text: "Access comes from role grants. Each grant gives one role to one user at one site (farm). A user can hold several roles at several sites. The workbench and the server always check your live grants, so a change takes effect on the next page load.",
            },
            {
              kind: "statuses",
              rows: [
                {
                  status: "tenant_admin",
                  text: "Organization administrator (`tenant_admin`). Opens the Admin console, manages users, roles, units of measure, and organization settings, and can use every workbench module across the organization.",
                },
                {
                  status: "inventory_manager",
                  text: "Runs day-to-day inventory at a site: locations, catalog, consume, all three procurement tabs, receipt intake, transfers, ledger corrections, replenishment policies and dispatch, feed mill, and assigning role grants at that site.",
                },
                {
                  status: "approver",
                  text: "Raises and approves or rejects purchase requests, and approves or rejects replenishment requests. Cannot create purchase orders or receive goods.",
                },
                {
                  status: "veterinarian",
                  text: "Uses Compliance: animal groups, issuing and revoking VFDs, evidence, and withdrawal clearance.",
                },
                { status: "procurement_requests", text: "Can only raise purchase requests (Procurement → Requests)." },
                { status: "procurement_orders", text: "Can only create, confirm, and cancel purchase orders (Procurement → Orders), including converting approved requests." },
                { status: "procurement_receive", text: "Can only receive confirmed purchase-order lines (Procurement → Receive at site)." },
              ],
            },
            {
              kind: "p",
              text: "Organization administrators can also create custom roles that bundle any of the permissions below. See the Admin guide.",
            },
          ],
        },
        {
          id: "permissions",
          title: "Permissions and the modules they unlock",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "locations.manage", text: "Locations." },
                { status: "catalog.manage", text: "Catalog." },
                { status: "stock.consume", text: "Consume (and reading VFDs to pick one)." },
                { status: "procurement.requests", text: "Procurement → Requests (raise requests)." },
                { status: "procurement.approve", text: "Procurement → Requests (approve or reject)." },
                { status: "procurement.orders", text: "Procurement → Orders, and converting approved requests." },
                { status: "procurement.receive", text: "Procurement → Receive at site." },
                { status: "receipts.intake", text: "Receipt intake." },
                { status: "transfers.manage", text: "Transfers." },
                { status: "ledger.correct", text: "Ledger corrections: reverse movements, fix PO/transfer metadata, view audit history." },
                { status: "counts.manage", text: "Inventory counts (server-side; no workbench screen yet)." },
                { status: "replenishment.manage", text: "Replenishment: stock policies, evaluation, dispatch." },
                { status: "replenishment.approve", text: "Replenishment: approve or reject requests." },
                { status: "compliance.manage", text: "Compliance." },
                { status: "feed_mill.manage", text: "Feed mill." },
                { status: "grants.assign", text: "Role grants screen (assign roles at your site)." },
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "Some modules can also be switched off for the whole organization (Transfers, Ledger corrections, Replenishment, Compliance, Feed mill). A switched-off module disappears from the sidebar and from this manual, even for administrators.",
            },
          ],
        },
        {
          id: "conventions",
          title: "Conventions used on every screen",
          blocks: [
            {
              kind: "list",
              items: [
                "Every field has a short help line under its label. Fields marked required must be filled before the button works.",
                "Optional date-time fields such as `Occurred at (optional)` default to the current server time (UTC) when left blank. Fill them only to back-date an event.",
                "Optional `Code` fields generate an 8-character hexadecimal code when left empty.",
                "Long identifiers (UUIDs) are shown shortened to their first 8 characters in lists. Full ids appear where you need to copy them, such as `txn` ids after a consume.",
                "The ledger is never edited or deleted. If you record something wrong, post a correction in `Ledger corrections` and then record it again correctly.",
                "Every save is protected against accidental double submission. If you see `IDEMPOTENCY_KEY_CONFLICT`, the form was re-sent with different data under the same submit; simply submit again.",
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            { kind: "subheading", text: "A module I need is not in the sidebar." },
            {
              kind: "p",
              text: "Either you do not hold a role that includes it at any site, or the module is switched off for your organization. Ask an organization administrator. After the grant is assigned, reload the page.",
            },
            { kind: "subheading", text: "I see `FORBIDDEN` even though the module is visible." },
            {
              kind: "p",
              text: "Roles are per site. You may have the role at another farm but not at the site of your working location. Switch the working location, or ask for a grant at this site.",
            },
            { kind: "subheading", text: "Where is the stock balance stored?" },
            {
              kind: "p",
              text: "Nowhere as a typed number — it is always the sum of ledger movements. That is why corrections are new movements, not edits.",
            },
          ],
        },
      ],
      related: ["dashboard", "locations", "catalog", "procurement", "admin"],
      terms: ["tenant", "tenant-slug", "access-request", "working-location", "role-grant", "permission", "ledger", "global-search", "module-flag", "idempotency-key", "uuid"],
    },

    insights: {
      title: "Insights",
      summary:
        "Management view of what the operation buys, holds, uses, wastes, and lets expire, in quantity and money, for any slice of the organization: site, barn, production stage, product category, product, or supplier. This guide explains how to read every KPI card, chart, and table on the Panel Insights tabs.",
      audience:
        "Directors and managers with the `insights.view` permission. Money columns also need `insights.cost.view`.",
      sections: [
        {
          id: "overview",
          title: "What Insights is for",
          blocks: [
            {
              kind: "p",
              text: "Insights helps you find where purchasing and stock decisions cost the operation money. Every figure is calculated when you open the page from the ledger, purchase orders, receipts, and lots. On the Panel, Insights appears as tabs under the Dashboard title: `Overview`, `Purchasing`, `Month by month`, `Stock`, `Waste`, `Expiry` (Compliance on), `Balance`, and `Deep Analysis` (when cost Insights are allowed).",
            },
            {
              kind: "list",
              items: [
                "**Where does the money go?** Spend committed on purchase orders, spend actually received, and the cost of what each site, barn, or stage consumed.",
                "**Where are we overbought?** Products whose stock lasts longer than the limit your organization set.",
                "**Where are we short?** Products about to run out, or already out while still in use.",
                "**What do we lose?** Waste and stock that is about to expire.",
                "**Are we buying well?** Paid price against agreed price, month-by-month purchase trends, and purchases that rose period over period.",
              ],
            },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "You need the `insights.view` permission, through the `director` role or a custom role. Organization administrators always have it.",
                "Money (spend, cost, value) needs `insights.cost.view` as well. Without it you see the same pages in quantities only. `Deep Analysis` also needs cost view.",
                "Your administrator decides which part of the organization you see (see `Your scope`). An empty page says `Nothing in this slice.` The `Scope` line names the whole organization, a limited Insights scope, or the sites on your role.",
                "Costs come from receipts. A product received through Procurement has a cost.",
                "Administrators choose which tabs appear. A missing tab is usually turned off under Admin → Insights, not a bug.",
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "Open Insights from the tabs on the Panel (`/`), or land on `/insights` after sign-in when your organization sets that landing for your role.",
            },
          ],
        },
        {
          id: "access",
          title: "Your scope",
          blocks: [
            {
              kind: "p",
              text: "Scope is the part of the organization you are allowed to see. Filters on the page can only narrow it, never widen it.",
            },
            {
              kind: "list",
              items: [
                "**Whole organization:** set by an organization administrator for directors who oversee every farm.",
                "**From your site roles** (default): the sites where you hold a role with Insights access.",
                "**Restricted:** narrower rules on top of that, by site, barn, production stage, product category, product, or supplier.",
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "Scope is checked on the server every time a page loads. Changing it takes effect on your next page load. When money is hidden for your role, the page still loads and a `Money is hidden for your role.` note appears.",
            },
          ],
        },
        {
          id: "filters",
          title: "Chrome, filters, and time",
          blocks: [
            {
              kind: "subheading",
              text: "Page actions",
            },
            {
              kind: "list",
              items: [
                "`Save this page as PDF` prints the current tab as it looks, then the other enabled tabs, so you can keep a file from the browser print dialog.",
                "`Export CSV` needs `insights.export` and downloads the rows and money columns you can see for this tab. The download is recorded.",
                "`Configure Insights` opens Admin Insights when your role may configure or assign scope.",
              ],
            },
            {
              kind: "subheading",
              text: "Filter fields",
            },
            {
              kind: "fields",
              rows: [
                { name: "Show filters / Hide filters", required: false, text: "Expands or collapses the shared filter panel. The summary line under the tabs always names what is active." },
                { name: "Site", required: false, text: "One site, or all sites in your scope." },
                { name: "Barn", required: false, text: "One barn. Some purchasing figures exist only per site." },
                { name: "Stage", required: false, text: "Production stage taken from the location." },
                { name: "Category", required: false, text: "Product class, for example medical products or supplies." },
                { name: "Product", required: false, text: "One catalog item." },
                { name: "Supplier", required: false, text: "One supplier." },
                { name: "Group by", required: false, text: "The dimension used for rows on Purchasing, Stock, and Waste. Overview and Month by month do not group." },
                { name: "Month cut", required: false, text: "A calendar month. Headers mark `open` (still running through today), `closed` (finished), or `partial` (custom range that does not fill a month)." },
                { name: "From / To", required: false, text: "Custom date range instead of a month cut." },
                { name: "Bucket", required: false, text: "Day, week, month, quarter, or year for trend sparks and series where the API buckets history." },
                { name: "Currency", required: false, text: "Keep money figures in one currency. Amounts in different currencies are never added together." },
                { name: "Clear", required: false, text: "Drops filter query params and returns to the default horizon." },
              ],
            },
            {
              kind: "list",
              items: [
                "Every filter is part of the page address. Bookmark it, share it, or use Back to return to the same view.",
                "When use is not recorded in the organization, a banner says consumed figures mirror receipts.",
                "Stock also offers a `Scenario` block for cover limits on this view only (see Stock).",
              ],
            },
          ],
        },
        {
          id: "reading-kpis",
          title: "How to read KPI cards",
          blocks: [
            {
              kind: "p",
              text: "Most Insights tabs open with a `Key figures` strip (and Overview also has `Stock pressure`). Each card is meant to be scanned top to bottom before you open a table.",
            },
            {
              kind: "fields",
              rows: [
                { name: "Section title + ?", required: true, text: "Names the strip. Hover or focus `?` for a short definition of what the strip measures under the current filters." },
                { name: "Label", required: true, text: "The measure name (`Received`, `Waste rate`, `Out of stock`, …)." },
                { name: "Spark line", required: false, text: "Mini trend oldest → newest when the API returns a series of at least two buckets. Decorative; the big number and delta carry the values." },
                { name: "Value", required: true, text: "Primary figure: money, percent, ratio, place count, or an em dash when empty." },
                { name: "Delta", required: false, text: "Change versus the previous span of equal length (`↑` / `↓` / `→` percent, or money vs prior). Color follows direction; the arrow is never the only cue." },
                { name: "Detail", required: false, text: "Secondary line: movement or place counts, `Above target`, extra currencies (`Also …`), or notes." },
                { name: "Tone", required: false, text: "Card edge uses neutral, ok, warn, risk, or excess so pressure and healthy flow read differently at a glance." },
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "Cards refresh when filters change. Which Overview cards appear follows Admin → Insights display settings (`received_spend`, `consumed_cost`, `excess_value`, `waste`, quantity variants, and related codes).",
            },
          ],
        },
        {
          id: "overview-page",
          title: "Overview tab",
          blocks: [
            {
              kind: "p",
              text: "`Overview` is the home scorecard for the filtered period. Read the attention chips first, then the KPI strips, then the cover tables and purchase tables below.",
            },
            {
              kind: "subheading",
              text: "Needs attention",
            },
            {
              kind: "list",
              items: [
                "Appears when any place is out of stock, at risk, or has waste movements in range.",
                "Chips show `Out of stock`, `At risk`, and `Waste` with counts or money.",
                "`Open in Balance` and `Open in Expiry` jump to the detailed tabs without clearing your filters where they still apply.",
              ],
            },
            {
              kind: "subheading",
              text: "Stock pressure",
            },
            {
              kind: "fields",
              rows: [
                { name: "Out of stock", required: false, text: "Places with zero on hand while the product is still in use." },
                { name: "At risk", required: false, text: "Places whose days of cover sit below the at-risk minimum." },
                { name: "Excess stock", required: false, text: "Places above the excess cover limit; may show money tied up plus the place count." },
              ],
            },
            {
              kind: "subheading",
              text: "Key figures",
            },
            {
              kind: "fields",
              rows: [
                { name: "Received", required: false, text: "What was paid on receipts in the range, with movement count, prior-period delta, and spark when series exist." },
                { name: "Consumed", required: false, text: "What was used, valued at lot cost. Hidden when consumption mirrors receipts; then a proxy note explains it." },
                { name: "Waste", required: false, text: "Write-off cost in the range and movement count." },
                { name: "Turnover", required: false, text: "Consumed cost ÷ average inventory value at month-ends in the range. A full year is often compared with 6–12; that band is a comparison, not a second formula." },
                { name: "Reporting currency", required: false, text: "Converted Received / Consumed / Waste totals when an administrator set a reporting currency. Lists currencies with no rate instead of inventing a conversion." },
              ],
            },
            {
              kind: "subheading",
              text: "Cover tables",
            },
            {
              kind: "list",
              items: [
                "`Excess stock` and `At risk` tables list product, site, days of cover, status, and `Open orders` when Procurement is in your role.",
                "Status badges match Stock: Healthy, Excess stock, At risk, Out of stock.",
              ],
            },
            {
              kind: "subheading",
              text: "Purchase tables on Overview",
            },
            {
              kind: "list",
              items: [
                "`Purchases that rose` lists products whose ordered quantity increased period over period (see that section).",
                "`Purchases and what was used` shows purchase-order lines and how those lots were used (same table as Purchasing).",
              ],
            },
          ],
        },
        {
          id: "purchasing",
          title: "Purchasing tab",
          blocks: [
            {
              kind: "subheading",
              text: "KPI strip",
            },
            {
              kind: "fields",
              rows: [
                { name: "Committed", required: true, text: "Quantity × agreed price on confirmed purchase-order lines. Cancelled orders and lines are left out. Detail is movement count; spark and delta compare to the prior equal span." },
                { name: "Received", required: true, text: "Quantity × the price actually paid on receipts in range." },
              ],
            },
            {
              kind: "subheading",
              text: "Purchases and what was used",
            },
            {
              kind: "p",
              text: "Each row is one purchase-order line. Used, wasted, and still on hand are the lots that line created. Use column prefs and filters to reorder, hide, or search columns.",
            },
            {
              kind: "fields",
              rows: [
                { name: "Purchase order", required: true, text: "PO number and line." },
                { name: "Product / Supplier / Site", required: true, text: "Catalog and place identity for the line." },
                { name: "Ordered / Received", required: true, text: "Quantities on the line and what actually arrived." },
                { name: "Consumed", required: false, text: "Shown when use is recorded; otherwise the table follows the receipt proxy." },
                { name: "Used?", required: false, text: "`Consumed`, `Partly`, `Not consumed`, or `Not received`." },
                { name: "Waste / Still on hand", required: false, text: "Written off vs remaining from lots created by this line." },
                { name: "Movements", required: false, text: "Ledger movement count tied to those lots." },
                { name: "Opportunity", required: false, text: "Suggested next step: purchases that rose, paid more than ordered, buy less, renegotiate, use before expiry, cut waste, or Healthy." },
                { name: "Tags", required: false, text: "Catalog tags when the column is enabled." },
              ],
            },
            {
              kind: "note",
              tone: "warn",
              text: "Rows highlight when the line is overbought or paid above the agreed price beyond tolerance.",
            },
            {
              kind: "subheading",
              text: "Paid versus ordered",
            },
            {
              kind: "list",
              items: [
                "One row per group (from `Group by`) and currency.",
                "Money is (paid price − agreed price) × received quantity for receipts in the same currency as the line.",
                "`Above agreed price` appears when the variance exceeds your price tolerance (default 2%).",
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "Use `Group by` Supplier with one product selected to compare suppliers. Lead-time tolerance and fill-rate grace are organization thresholds under Admin → Insights, not charts on this page.",
            },
          ],
        },
        {
          id: "monthly",
          title: "Month by month tab",
          blocks: [
            {
              kind: "p",
              text: "`Purchases month by month, by product` shows every registered product as a row and each month in range as a column. Confirmed purchase-order lines are grouped by the order’s purchase date (invoice date; confirmation day when none was recorded).",
            },
            {
              kind: "fields",
              rows: [
                { name: "Show", required: true, text: "`All`, `Money`, `Quantity`, or `Purchases` (line counts). Money and purchase counts combine across units; quantity lists each unit when a product was bought in more than one." },
                { name: "Find a product", required: false, text: "Filters rows by code, name, or tag." },
                { name: "Hide products with no purchases", required: false, text: "Hides rows that are all dashes in the visible months." },
                { name: "Download", required: false, text: "CSV or Excel of the filtered table." },
              ],
            },
            {
              kind: "list",
              items: [
                "Month headers mark `open` or `closed`. An open month runs through today and can still change.",
                "Each month cell shows its change against the month before (`new`, or ▲/▼ percent) for money and purchase counts.",
                "A dash means that product was not bought in that month. The Total column sums the visible metrics across months.",
                "The footer counts how many of the registered products are shown after search and empty filters.",
              ],
            },
          ],
        },
        {
          id: "bought-ahead",
          title: "Purchases that rose",
          blocks: [
            {
              kind: "p",
              text: "A product is listed when the ordered quantity rose from one month to the next. On Balance with a weekly window, Weeks compares one week with the next. The block appears on Overview and links from Balance when you scrub or pin a chart period.",
            },
            {
              kind: "fields",
              rows: [
                { name: "Previous / Later", required: true, text: "Ordered quantity in the earlier period and the later period." },
                { name: "Increase", required: true, text: "Signed quantity badge: positive (rose), zero, or negative. Tone matches Balance band chips (over / within / under)." },
                { name: "Money", required: false, text: "Committed spend associated with the later period when cost is visible." },
                { name: "Product / Site / UoM", required: true, text: "Where the rise happened." },
              ],
            },
            {
              kind: "list",
              items: [
                "When linked from Balance, the table filters to rises around the chart period under your cursor (or pinned focus). Rows for the charted product sort first; other sites and products that rose into the same period stay listed for comparison.",
                "An empty focus state means no purchase rose into or out of that period in the window.",
              ],
            },
          ],
        },
        {
          id: "stock",
          title: "Stock and cover",
          blocks: [
            {
              kind: "subheading",
              text: "KPI strip",
            },
            {
              kind: "fields",
              rows: [
                { name: "On hand", required: true, text: "Inventory value in scope (when cost is visible) plus the place count." },
                { name: "Excess stock / At risk / Out of stock", required: false, text: "Place counts by status; cards appear only when that status has at least one row." },
              ],
            },
            {
              kind: "subheading",
              text: "Days of cover table",
            },
            {
              kind: "fields",
              rows: [
                { name: "Product / Site", required: true, text: "Place identity. Group by site, barn, stage, or product changes the grain of rows." },
                { name: "On hand", required: true, text: "Quantity and UoM from the ledger." },
                { name: "Days of cover", required: true, text: "On hand ÷ average daily use for the organization’s (or scenario) basis." },
                { name: "Status", required: true, text: "`Healthy`, `Excess stock`, `At risk`, or `Out of stock`." },
              ],
            },
            {
              kind: "list",
              items: [
                "At risk means fewer days of cover than the minimum (default 14). Excess means more than the maximum (default 90).",
                "Out of stock means nothing left while the product is still being used.",
                "`Scenario` lets you try other at-risk days, excess days, and daily-use basis on this page. It is not saved for others until you choose `Save as default` (configure permission).",
                "Long lists show the first page of rows with a count of the rest; PDF print expands every row.",
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "A product with no recent use is not called excess. There is no demand to measure it against.",
            },
          ],
        },
        {
          id: "waste",
          title: "Waste and adjustments",
          blocks: [
            {
              kind: "subheading",
              text: "KPI strip",
            },
            {
              kind: "fields",
              rows: [
                { name: "Waste", required: true, text: "Write-off cost (quantity × lot cost) kept separate per currency, plus movement count and prior-period delta." },
                { name: "Waste rate · {currency}", required: false, text: "Waste cost ÷ (consumed cost + waste cost). Detail shows `Above target` when the rate exceeds the organization target (default 3%)." },
              ],
            },
            {
              kind: "subheading",
              text: "Reasons table",
            },
            {
              kind: "fields",
              rows: [
                { name: "Group by", required: true, text: "Site, barn, stage, item, or supplier depending on the filter." },
                { name: "Count", required: true, text: "Waste movements in the group." },
                { name: "Reasons", required: true, text: "Codes recorded on the movements: Cold chain break, Contaminated, Damaged, Expired, Spill." },
              ],
            },
          ],
        },
        {
          id: "expiry",
          title: "Expiry exposure",
          access: MODULE_ACCESS.insightsExpiry,
          blocks: [
            {
              kind: "p",
              text: "With Compliance on, `Expiry` shows the value of stock expiring inside your windows and the value already expired. Windows are set in Admin → `Expiry exposure`. The daily expiry scan uses the same horizon.",
            },
            {
              kind: "subheading",
              text: "KPI strip",
            },
            {
              kind: "fields",
              rows: [
                { name: "Expiring", required: false, text: "Lot count (and money when visible) inside the configured windows." },
                { name: "Expired lots", required: false, text: "Lots already past expiry, with money when visible." },
              ],
            },
            {
              kind: "subheading",
              text: "Expiry exposure chart",
            },
            {
              kind: "list",
              items: [
                "Horizontal bars for each `Within {days} days` window, then `Expired lots`, then `Lots without an expiry date`.",
                "Money is on-hand quantity times what was paid for that lot, kept separate per currency.",
                "Dated feed lots stay out of the windows until an administrator turns on `expiry_include_feed`. Lots without a date are never hidden.",
              ],
            },
            {
              kind: "subheading",
              text: "Lots closest to expiry",
            },
            {
              kind: "fields",
              rows: [
                { name: "Lot / Product / Site", required: true, text: "Identity of the lot and where it sits." },
                { name: "Days left", required: true, text: "Calendar days until expiry (negative when expired)." },
                { name: "Status", required: true, text: "`Healthy`, `Expiring`, or `Expired`." },
              ],
            },
            {
              kind: "list",
              items: [
                "Expiring rows offer `Open transfers` and `Record consumption` when those modules are in your role.",
                "The Panel triage list shows lots inside the first window, with `See all {n} lots in this window` linking here.",
              ],
            },
          ],
        },
        {
          id: "balance",
          title: "Balance tab",
          blocks: [
            {
              kind: "p",
              text: "Balance compares ordered, received, and consumed quantities per product and site against a moving-average band. Received is supplier receipts plus transfers in. Above-band alerts show while the period is still open; below-band alerts show for the last closed period.",
            },
            {
              kind: "subheading",
              text: "Alert chips and window summary",
            },
            {
              kind: "list",
              items: [
                "Chips count rows above band and below band in the loaded data.",
                "The summary reads like `3-period monthly moving average · band ±25%` — that is the balance window driving alerts and the shaded band on the charts.",
                "`Save my dashboard` stores your Balance filters and chart window for this browser user.",
              ],
            },
            {
              kind: "subheading",
              text: "Balance filters",
            },
            {
              kind: "fields",
              rows: [
                { name: "Period", required: true, text: "`Current (in progress)` or `Last complete`." },
                { name: "Site / Product / Tags", required: false, text: "Narrow which rows load." },
                { name: "Show", required: false, text: "Which metrics appear in the table: all, purchase orders, received, consumed, or consume/purchase ratio only." },
                { name: "Alerts only", required: false, text: "Hides rows that are within band." },
              ],
            },
            {
              kind: "subheading",
              text: "Chart time window",
            },
            {
              kind: "list",
              items: [
                "`Alert` uses the moving window saved in the band settings (granularity × lookback).",
                "`Days` / `Weeks` / `Months` run from earliest purchase through today, or last 1–12 months.",
                "`Custom dates` uses From/To. `Group columns by` sets day, week, or month buckets.",
                "`All in view` resets Balance zoom so both charts show every period in the window.",
              ],
            },
            {
              kind: "subheading",
              text: "Balance history chart",
            },
            {
              kind: "list",
              items: [
                "Purchase orders and receipts plot up; consumption plots down. Each side of the axis fits typical values so a huge receipt does not crush the burn band; tips mark outliers.",
                "`Y scale`: `Totals` (absolute UoM), `% baseline` (0% = moving-average consumption; shaded normal burn about −75% to −125%), `PoP Δ` / `PoP %` (period-over-period change), or `Log`.",
                "Scrub or arrow-key through periods; click pins focus. Magnify periods with zoom; drag the height handle to resize.",
                "Chart alerts call out consumption spikes, under-consumption, replenishment below expected, and overdue reorder cycles.",
              ],
            },
            {
              kind: "subheading",
              text: "Purchases chart",
            },
            {
              kind: "list",
              items: [
                "Every period in the window is a column (zero when nothing was ordered), using the invoice date (or confirmation date).",
                "Toggle `Qty` vs `Amount`. The solid line is the trend; the shaded band matches the alert moving-average window.",
                "Bars read as under / on / over the trend relative to that band.",
              ],
            },
            {
              kind: "subheading",
              text: "By product and site table",
            },
            {
              kind: "fields",
              rows: [
                { name: "Product / Site", required: true, text: "Row identity. Tags column optional." },
                { name: "Period start / end", required: true, text: "The alert period for the row (or the chart-focused period while scrubbing)." },
                { name: "Purchase dates", required: false, text: "Invoice or confirmation dates contributing to orders in the period." },
                { name: "Purchase orders / Received / Consumed / Consume / purchase", required: false, text: "Metric columns with band status chips and expected lower–upper range." },
              ],
            },
            {
              kind: "list",
              items: [
                "While you scrub or pin the chart, the focused product row shows that period’s figures; other rows stay visible but quieter.",
                "Received may split into Suppliers vs Transfers in.",
                "A row without enough closed periods is `Not enough history`. Alerts start after the lookback (default 3 periods). Band width comes from the organization unless a site, category, or product override applies — the row shows provenance.",
              ],
            },
          ],
        },
        {
          id: "deep-analysis",
          title: "Deep Analysis",
          blocks: [
            {
              kind: "p",
              text: "`Deep Analysis` runs a fixed, objective analysis on the data that feeds your organization’s active Insights reports — not on the current chart or saved view alone. It needs `insights.cost.view` and the tab enabled. Findings cite the rule and the numbers behind them.",
            },
            {
              kind: "subheading",
              text: "Configure and run",
            },
            {
              kind: "fields",
              rows: [
                { name: "Active reports included", required: true, text: "Only reports enabled in Insights configuration are used. Overview stays on; others follow admin toggles (Expiry needs Compliance)." },
                { name: "Place and horizon", required: false, text: "Site, barn, stage, month cut or From/To, and optional Stock scenario fields." },
                { name: "Balance window and band", required: false, text: "When Balance is enabled, these set the analysis window if From/To are empty." },
                { name: "Bypass cache and recompute", required: false, text: "Forces a fresh run instead of a cached snapshot." },
              ],
            },
            {
              kind: "subheading",
              text: "How to read the result",
            },
            {
              kind: "fields",
              rows: [
                { name: "Consensus badge", required: true, text: "`Confirmed Critical`, `Confirmed Warning`, `Divergent — Watch`, or `Healthy`." },
                { name: "Primary bottleneck", required: true, text: "The main problem class (stock-out, excess, waste rate, bought ahead, purchase price variance, near expiry, or none)." },
                { name: "Recommended action", required: true, text: "Disposition such as expedite a PO, transfer from excess, renegotiate, prioritize FEFO, hold and verify, or no intervention." },
                { name: "Ensemble risk", required: true, text: "Combined risk score with an escalation signal bar." },
                { name: "Inferred alerts", required: false, text: "Title, severity (Critical / Warning / Info), explanation, action, and exposure money." },
                { name: "Key insights", required: false, text: "Headline, sentiment (Positive / Negative / No signal), narrative, and impact money." },
                { name: "Aspect signals", required: false, text: "Overall health plus financial performance, demand & consumption, operations & supply, and near-term outlook, with probability bars." },
                { name: "Kev-flagged distressed sites", required: false, text: "Per-site health when the analysis breaks sites out." },
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "If the run fails, core Insights tables remain available. A cached badge means you are looking at a previous successful snapshot.",
            },
          ],
        },
        {
          id: "statuses",
          title: "Statuses and alerts",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "Above band", text: "Period quantity is higher than the upper edge of the moving-average band." },
                { status: "Below band", text: "Quantity is lower than the band on a closed period." },
                { status: "Within band", text: "Normal for that metric." },
                { status: "Not enough history", text: "Too few completed periods to compute an average." },
                { status: "Healthy / Excess / At risk / Out of stock", text: "Cover statuses on Stock and Overview cover tables." },
                { status: "Healthy / Expiring / Expired", text: "Lot statuses on Expiry." },
                { status: "Above agreed price", text: "Paid-versus-ordered variance beyond tolerance." },
                { status: "Above target", text: "Waste rate above the organization target." },
              ],
            },
            {
              kind: "list",
              items: [
                "While a period is open, only above-band alerts are raised. Below-band alerts appear once the period closes.",
                "Card codes for Insights display settings: `received_spend`, `consumed_cost`, `excess_value`, `waste`, `expiring`, `received_qty`, `consumed_qty`, `excess_cover`, `waste_qty`, `expiring_lots`.",
                "Card codes for the Panel triage: `alerts_above`, `alerts_below`, `stock_outs`, `replenishment_or_baseline`, `insufficient_history`.",
              ],
            },
          ],
        },
        {
          id: "actions",
          title: "Acting on an alert",
          blocks: [
            {
              kind: "steps",
              items: [
                "Open the alert. The text names the band or the cover limit and the next step.",
                "Follow the link. It opens Procurement, Transfers, Consumption, the ledger, Balance, or the product with the product and site already filled in.",
                "If the module is off or not in your role, the link explains that and stops.",
              ],
            },
          ],
        },
        {
          id: "saved-views",
          title: "Saved views and export",
          blocks: [
            {
              kind: "p",
              text: "`Save this view` stores the current filters for you. Share it only if you can configure Insights; then other people in the organization see it. `Delete view` removes a view you own. Shared views are read-only for everyone else. `Export CSV` needs `insights.export` and downloads the same rows and money columns you can see. The download is recorded.",
            },
          ],
        },
        {
          id: "settings",
          title: "Who configures what",
          blocks: [
            {
              kind: "list",
              items: [
                "Organization administrators set defaults, overrides, scope, cards, landing pages, tab visibility, the reporting currency, and configuration files under Admin → Insights.",
                "Everyone else sees the figures those settings produce. A scenario on Stock changes only your screen until you save it as default.",
                "Balance window defaults live under Admin → Balance window; individuals can still save a personal dashboard layout on the Balance tab.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Messages and how to fix them",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "INSIGHTS_SCOPE_FORBIDDEN", meaning: "That site or filter is outside your scope.", fix: "Clear the filter, or ask an administrator to widen your scope." },
                { code: "INSIGHTS_COST_FORBIDDEN", meaning: "The page is only about money, and your role cannot see cost.", fix: "Ask for `insights.cost.view`, or stay on pages that also show quantities." },
                { code: "INSIGHTS_RANGE_TOO_LARGE", meaning: "The dates cover more days than the organization allows.", fix: "Shorten the range or add a filter." },
                { code: "INSIGHTS_FEATURE_DISABLED", meaning: "That Insights page is off for the organization.", fix: "An administrator turns it on under Insights configuration." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            {
              kind: "subheading",
              text: "Why are two currencies never added together?",
            },
            {
              kind: "p",
              text: "Each amount stays in the currency it was paid in. Pick `Currency` on the filter bar to keep one of them. A reporting currency, when an administrator sets one, adds a separate converted total using the rate in effect on the receipt date. Amounts with no rate stay in their own currency.",
            },
            {
              kind: "subheading",
              text: "Why is a page empty?",
            },
            {
              kind: "p",
              text: "`Nothing in this slice.` means the filters leave no rows. The `Scope` line says whether you are looking at the whole organization, a limited Insights scope, or the sites on your role. Ask an administrator to review scope when that line is narrower than you expected.",
            },
            {
              kind: "subheading",
              text: "Where is the old Balance table on the home Panel?",
            },
            {
              kind: "p",
              text: "It lives under the `Balance` tab (and still opens from `View balance` on a triage alert). The address `/counts` redirects there.",
            },
          ],
        },
      ],
      related: ["dashboard", "procurement", "suppliers", "ledger", "replenishment", "compliance", "admin"],
      terms: [
        "balance-report",
        "moving-average-band",
        "balance-window",
        "ledger",
        "lot",
        "insights",
        "director",
        "data-scope",
        "committed-spend",
        "received-spend",
        "lot-cost",
        "consumed-cost",
        "days-of-cover",
        "excess-stock",
        "waste-rate",
        "ppv",
        "saved-view",
      ],
    },

    dashboard: {
      title: "Dashboard",
      summary:
        "Your operational home on the Panel: triage for what needs attention today, stock by site and barn, on-hand at your working location, and — when you have Insights — the full scorecard tabs for purchases, month-by-month trends, balance, waste, expiry, and deep analysis.",
      audience:
        "Everyone sees working stock and the stock situation for their sites. Alerts are for inventory managers, approvers, directors, and organization administrators. Insights tabs need `insights.view`.",
      sections: [
        {
          id: "overview",
          title: "What the Dashboard shows",
          blocks: [
            {
              kind: "list",
              items: [
                "**Needs attention cards:** alerts above band this period, alerts below band last period, products out of stock, and replenishment drafts waiting (when Replenishment is on) or products without a baseline yet.",
                "**Alert list:** one row per product, site, and measure outside its usual range, with guidance and an action.",
                "**Expiring lots** (Compliance + Insights): lots inside the first expiry window, with links to act.",
                "**Stock situation:** on-hand by site or barn, with days of cover and status.",
                "**Working stock:** what is at your working location right now.",
                "**Insights tabs** (when allowed): Overview, Purchasing, Month by month, Stock, Waste, Expiry, Balance, Deep Analysis — see the Insights guide for how to read every KPI, chart, and table.",
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "`Save this page as PDF` on the Panel prints the enabled Insights tabs as a multi-section report. Full reading instructions for those tabs are in the Insights manual.",
            },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "Working stock appears after you choose a working location in the header.",
                "Alerts need the `inventory_manager` or `approver` role at a site, `insights.view`, or organization administrator. Without them you see that alerts are restricted.",
                "You see only the sites (and barns) your organization allows you to see.",
                "Insights tabs appear only when Insights is enabled and your role may view them. Administrators choose which tabs are on.",
              ],
            },
          ],
        },
        {
          id: "tabs",
          title: "Panel tabs",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Overview", required: false, text: "Scorecard: attention chips, stock pressure, key figures, cover tables, purchases that rose, and purchase lines vs use." },
                { name: "Purchasing", required: false, text: "Committed vs received spend, purchase lines vs use, paid versus ordered." },
                { name: "Month by month", required: false, text: "Product × month purchase grid with money, quantity, or purchase counts." },
                { name: "Stock", required: false, text: "Inventory value, cover table, and optional scenario limits." },
                { name: "Waste", required: false, text: "Waste cost, waste rate vs target, and reasons." },
                { name: "Expiry", required: false, text: "Expiry exposure chart and lots closest to expiry (Compliance on)." },
                { name: "Balance", required: false, text: "Ordered / received / consumed vs moving-average band, with history and purchases charts." },
                { name: "Deep Analysis", required: false, text: "Configured deep financial analysis when cost Insights are allowed." },
              ],
            },
            {
              kind: "p",
              text: "Open `Help → Insights` (or the Insights help link from an Insights tab) for the full how-to-read guide for each KPI strip, chart, and table. The sections below cover the home triage rail that is unique to the Panel.",
            },
          ],
        },
        {
          id: "kpis",
          title: "The cards",
          blocks: [
            {
              kind: "fields",
              rows: [
                {
                  name: "Above band",
                  required: true,
                  text: "Measures higher than usual in the current period.",
                },
                {
                  name: "Below band (last period)",
                  required: true,
                  text: "Measures lower than usual in the last closed period.",
                },
                {
                  name: "Out of stock",
                  required: true,
                  text: "Products with no stock and recent use.",
                },
                {
                  name: "Waiting approval",
                  required: false,
                  text: "Replenishment requests in draft (Replenishment on).",
                },
                {
                  name: "No baseline yet",
                  required: false,
                  text: "Rows without enough history (administrators see how to shorten the window).",
                },
              ],
            },
            {
              kind: "list",
              items: [
                "`Above band` opens Balance with alerts-only for the current period.",
                "`Below band (last period)` opens Balance for the previous period.",
                "`Out of stock` opens the Stock tab.",
                "`Waiting approval` opens Replenishment when that module is on.",
                "`No baseline yet` counts rows without enough closed periods for a moving average.",
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "Select the ⓘ next to any card to read its definition. It matches this manual. Which cards appear follows Admin Insights display settings for the Panel.",
            },
          ],
        },
        {
          id: "triage",
          title: "Working the alert list",
          blocks: [
            {
              kind: "steps",
              items: [
                "Start at the top. Above-band alerts come first, then the furthest outside their band.",
                "Read the product · site heading, the metric name (`Purchase orders`, `Received`, `Consumed`, `Consume / purchase`), the Above/Below badge, and the expected range (`{current} {uom}, expected {lower}–{upper} {uom}`).",
                "Read the guidance under the alert — it names what to check next.",
                "Select the action button. The target screen opens filtered to that product and site.",
                "Use Back to return. Your filters stay.",
              ],
            },
            {
              kind: "list",
              items: [
                "`View balance` opens the Balance chart and history for that row.",
                "Other actions: Open orders, Open ledger, Open transfers, Record consumption, Open product, Replenishment.",
                "Expiring-lot rows link to transfers or consumption for that product and site, with `See all {n} lots in this window` for the Expiry tab.",
                "When a module is off or outside your role, the action appears as explanation text instead of a dead link.",
                "`Nothing is outside its band.` means the quiet state — no alert rows.",
              ],
            },
          ],
        },
        {
          id: "situation",
          title: "Stock situation",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "On hand", required: true, text: "Stock at the site or barn, summed from the ledger." },
                {
                  name: "Days of cover",
                  required: true,
                  text: "On hand ÷ average daily use (basis set by your organization).",
                },
                { name: "Status", required: true, text: "`Healthy`, `At risk`, `Excess stock`, or `Out of stock`." },
              ],
            },
            {
              kind: "list",
              items: [
                "Switch `By site` / `By barn`.",
                "Select a product code to open its catalog page, or `Open in Stock` for the full Insights stock view with the same grain.",
              ],
            },
          ],
        },
        {
          id: "working-stock",
          title: "Working stock panel",
          blocks: [
            {
              kind: "list",
              items: [
                "Each line is one product with a positive on-hand quantity at the working location, with its unit of measure. Mixed bins (several products in one bin) are normal.",
                "Type in `Filter these lines…` to narrow the list by code or name.",
                "`Open in catalog` opens that item's detail page.",
                "`No positive on-hand lines` means nothing has been received here yet, or everything was consumed or transferred away.",
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "Looking for a movement, order, or request rather than a balance? Use the header search (`/`).",
            },
          ],
        },
        {
          id: "balance-window",
          title: "Balance window",
          blocks: [
            {
              kind: "p",
              text: "The summary above Balance alerts and on the Balance tab reads, for example, `3-period monthly moving average · band ±25%`. That is your organization's **balance window**.",
            },
            {
              kind: "list",
              items: [
                "Organization administrators configure defaults under Admin → Balance window.",
                "On the Balance tab you can also save a personal dashboard layout (`Save my dashboard`) for this browser.",
                "Some products or categories may have their own band; their alerts show that provenance.",
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "Changing the organization window changes alerts for everyone. A personal saved dashboard only changes how Balance opens for you.",
            },
          ],
        },
        {
          id: "balance",
          title: "Balance report",
          blocks: [
            {
              kind: "p",
              text: "Open the `Balance` tab (or `View balance` from an alert). You get alert chips, the moving-average window summary, Balance history and Purchases charts, purchases that rose (when linked), and the by-product-and-site table.",
            },
            {
              kind: "list",
              items: [
                "Ordered / received / consumed (and optional consume/purchase ratio) are compared to the moving-average band per product and site.",
                "Received includes supplier receipts plus transfers in from other sites.",
                "A row without enough closed periods is `Not enough history`. Alerts start after the lookback (default 3 periods).",
                "Full reading steps for every control, Y scale, zoom, and column are in `Help → Insights → Balance`.",
              ],
            },
          ],
        },
        {
          id: "filters",
          title: "Balance filters",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Period", required: true, text: "`Current (in progress)` raises only above-band alerts; `Last complete` includes below-band." },
                { name: "Site / Product / Tags", required: false, text: "Narrow which Balance rows load." },
                { name: "Show", required: false, text: "Which metric columns appear: all, purchase orders, received, consumed, or ratio only." },
                { name: "Alerts only", required: false, text: "Hides rows still within band." },
                { name: "Chart time window", required: false, text: "How far back Balance history and Purchases look, and how columns are grouped (Alert, Days, Weeks, Months, Custom, All history)." },
              ],
            },
            {
              kind: "note",
              tone: "tip",
              text: "Shared Insights filters (site, category, dates, currency) also apply from the Panel filter bar on Overview and analysis tabs. Balance keeps its own period and metric controls.",
            },
          ],
        },
        {
          id: "chart",
          title: "Balance charts",
          blocks: [
            {
              kind: "subheading",
              text: "Balance history",
            },
            {
              kind: "list",
              items: [
                "Purchase orders and receipts plot up; consumption plots down.",
                "Y scale: Totals, % baseline (normal burn band about −75% to −125%), period-over-period Δ or %, or Log.",
                "Scrub or pin a period to focus the table row; zoom magnifies periods; drag the height handle to resize.",
              ],
            },
            {
              kind: "subheading",
              text: "Purchases",
            },
            {
              kind: "list",
              items: [
                "One column per period in the window (zero when nothing was ordered), by invoice or confirmation date.",
                "Toggle quantity vs amount. Trend line and shaded band match the alert moving-average window.",
                "`All in view` resets zoom so both charts show the full window.",
              ],
            },
            {
              kind: "p",
              text: "See `Help → Insights → Balance` for the complete chart legend, alert callouts, and table focus behavior.",
            },
          ],
        },
        {
          id: "statuses",
          title: "Statuses",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "Above band", text: "The period's quantity is higher than the upper edge of the band." },
                { status: "Below band", text: "The quantity is lower than the band on a closed period." },
                { status: "Within band", text: "Normal." },
                { status: "Not enough history", text: "Too few completed periods to compute an average." },
                { status: "Out of stock", text: "Nothing on hand while the product is still in use." },
                { status: "Healthy / At risk / Excess stock", text: "Cover statuses on Stock situation and Insights Stock." },
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "While a period is still open, only above-band alerts are raised. Below-band alerts appear once the period closes.",
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            { kind: "subheading", text: "Where did the Balance table go?" },
            {
              kind: "p",
              text: "It is the `Balance` tab on the Panel (or opens from `View balance`). The old address `/counts` still works.",
            },
            { kind: "subheading", text: "How do I read Overview KPIs and the month-by-month grid?" },
            {
              kind: "p",
              text: "Open `Help → Insights`. Sections cover how to read every KPI card, chart, and table on those tabs.",
            },
            { kind: "subheading", text: "I see fewer sites than before." },
            {
              kind: "p",
              text: "Alerts now follow your site access exactly. Ask an administrator if a site is missing.",
            },
            { kind: "subheading", text: "Working stock is empty but I know there is stock." },
            {
              kind: "p",
              text: "Check the working location: stock lives in a specific bin. In simple mode, pick the barn that received the goods. With the pen/bin hierarchy on, pick the exact bin.",
            },
          ],
        },
      ],
      related: ["getting-started", "insights", "procurement", "consume", "admin"],
      terms: ["working-location", "stock-on-hand", "bin-contents", "balance-report", "moving-average-band", "balance-window"],
    },

    locations: {
      title: "Locations",
      summary:
        "Build your physical structure — farms (sites), buildings (barns), and optionally pens and bins — where stock is stored and tracked.",
      audience: "Inventory managers and organization administrators.",
      sections: [
        {
          id: "overview",
          title: "What Locations is for",
          blocks: [
            {
              kind: "p",
              text: "Every stock movement happens at a location. Locations form a tree: `site → barn → pen → bin`. Stock is tracked at the bin level. Roles are granted per site.",
            },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "You need the `inventory_manager` role or the `locations.manage` permission (organization administrators always have it).",
                "Decide whether you need pens and bins. By default the hierarchy is simple (site → barn) and each barn gets one default storage automatically. An organization administrator can turn on `Pen / bin hierarchy` in `Admin console → Workbench modules`.",
              ],
            },
          ],
        },
        {
          id: "hierarchy",
          title: "The two modes",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "Simple (default)", text: "You create sites and barns. Creating a barn also creates its default storage, so the barn can hold stock right away. Screens show only site → barn." },
                { status: "Pen / bin hierarchy", text: "You also create pens (animal-area groupings inside a barn) and bins (storage points). The working location picker then offers pen and bin. Each new barn still gets its default pen and bin, which you will see in the tree." },
              ],
            },
            {
              kind: "p",
              text: "Site = farm. Barn = building. Pen = animal-group area inside a barn. Bin = feed, medicine, or supply storage point where stock is tracked.",
            },
          ],
        },
        {
          id: "sites",
          title: "Create a site (farm)",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Name (used as code)", required: true, text: "Farm name, up to 64 characters. It is also the site's unique code in your organization." },
                { name: "Country", required: true, text: "Country of the farm, from the shared countries list." },
                { name: "Timezone", required: true, text: "Enabled after choosing a country and filtered to that country's timezones. This is the farm's local clock — it decides, for example, the calendar day when a withdrawal period ends." },
              ],
            },
            { kind: "steps", items: ["Fill the three fields.", "Click `Create site`. You see `Site created.` and the site appears in `Current tree`."] },
          ],
        },
        {
          id: "barns",
          title: "Create a barn (building)",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Select site", required: true, text: "Active farm that will own the barn." },
                { name: "Name (used as code)", required: true, text: "Building name, up to 64 characters, unique within that site." },
              ],
            },
            {
              kind: "p",
              text: "Click `Create barn`. In simple mode the message is `Barn created (default storage attached).`; with the hierarchy on it is `Barn created.`",
            },
          ],
        },
        {
          id: "pens-bins",
          title: "Create pens and bins (hierarchy on)",
          blocks: [
            { kind: "p", text: "These two forms appear only when the pen/bin hierarchy is enabled." },
            {
              kind: "fields",
              rows: [
                { name: "Pen → Barn id", required: true, text: "Parent barn, shown as `site · barn`." },
                { name: "Pen → Code", required: false, text: "Short code, unique within the barn. Leave empty for an 8-hex code." },
                { name: "Pen → Name", required: true, text: "Display name of the animal area." },
                { name: "Bin → Pen id", required: true, text: "Parent pen, shown as `site · barn · pen`." },
                { name: "Bin → Code", required: false, text: "Short code, unique within the pen. Leave empty for an 8-hex code." },
                { name: "Bin → Name", required: true, text: "Display name of the storage point." },
              ],
            },
          ],
        },
        {
          id: "tree",
          title: "Current tree, deactivate and activate",
          blocks: [
            {
              kind: "list",
              items: [
                "`Current tree` lists every site with its barns (and pens and bins when the hierarchy is on). Inactive nodes are tagged `inactive`.",
                "`Deactivate site` / `Deactivate` retires a node and everything under it: deactivating a site also retires its barns, pens, and bins. They disappear from the working location picker and selection lists, but their history stays intact. Nothing is ever hard-deleted.",
                "`Activate site` / `Activate` brings back only that node. Its children stay inactive; activate each one you need. Activating a barn also restores its default storage.",
              ],
            },
            {
              kind: "note",
              tone: "warn",
              text: "Deactivating a node does not move or zero its stock. Transfer or consume what is left first if the storage is really being emptied.",
            },
          ],
        },
        {
          id: "rules",
          title: "Rules the system enforces",
          blocks: [
            {
              kind: "list",
              items: [
                "Codes are unique within their parent: site per organization, barn per site, pen per barn, bin per pen.",
                "A bin can hold several different products at the same time.",
                "Role grants are per site, so creating a new site does not give anyone access to it automatically. Assign grants in `Admin console → Role grants`.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Messages and how to fix them",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "DUPLICATE_LOCATION_CODE", meaning: "Another location under the same parent already uses that name or code.", fix: "Choose a different name or code." },
                { code: "LOCATION_NOT_FOUND", meaning: "The parent you selected no longer exists in your organization.", fix: "Reload the page and pick again." },
                { code: "PEN_BIN_HIERARCHY_DISABLED", meaning: "Pens and bins cannot be created while the hierarchy is off.", fix: "Ask an organization administrator to enable `Pen / bin hierarchy`." },
                { code: "FORBIDDEN", meaning: "Your grants do not allow managing locations at that site.", fix: "Ask for the `inventory_manager` role or the `locations.manage` permission at that site. Organization administrators always have it." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            { kind: "subheading", text: "Can I rename or delete a location?" },
            { kind: "p", text: "Not from this screen. Deactivate it and create a new one. History always stays linked to the original." },
            { kind: "subheading", text: "Do I need pens and bins?" },
            { kind: "p", text: "Only if you track stock in several storage points within one barn. Many farms work well with barn-level default storage." },
          ],
        },
      ],
      related: ["getting-started", "admin", "procurement", "transfers"],
      terms: ["site", "barn", "pen", "bin", "default-storage", "pen-bin-hierarchy", "working-location", "soft-deactivate"],
    },

    suppliers: {
      title: "Suppliers",
      summary:
        "Register the vendors you buy from. Suppliers appear on catalog items, purchase orders, and receipt intake.",
      audience: "Inventory managers and organization administrators with `suppliers.manage`.",
      sections: [
        {
          id: "overview",
          title: "What this screen is for",
          blocks: [
            {
              kind: "p",
              text: "`Suppliers` is the vendor directory for the organization. Catalog and Procurement pick from this list; they no longer register suppliers themselves.",
            },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "You need the `inventory_manager` role or the `suppliers.manage` permission (organization administrators always have it).",
                "`catalog.manage` alone is not enough to open this screen.",
              ],
            },
          ],
        },
        {
          id: "register",
          title: "Register a supplier",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Code", required: false, text: "Supplier code. Leave empty for an 8-hex code." },
                { name: "Name", required: true, text: "Supplier name as shown in lists." },
                {
                  name: "Identification type",
                  required: false,
                  text: "Kind of identification number. The admin console sets the options and the value format: alphanumeric, numeric, or numeric with a check digit (9 to 15 digits, a hyphen, and one verification digit 0–9).",
                },
                {
                  name: "Identification number",
                  required: false,
                  text: "Tax or registry number (NIT, RUC, or similar). Leave blank if you do not have it.",
                },
                {
                  name: "Industry",
                  required: false,
                  text: "Sector the supplier works in. Suggestions come from industries already saved. Type a new one to register it.",
                },
                {
                  name: "Contacts",
                  required: false,
                  text: "People or desks. Phone, email, and webpage are optional channels on each contact. Mark one as the main contact; if you do not, the first contact becomes the main one.",
                },
              ],
            },
            { kind: "p", text: "Click `Register supplier`. The supplier becomes available on catalog items, purchase orders, and receipt intake." },
          ],
        },
        {
          id: "list",
          title: "Registered suppliers",
          blocks: [
            {
              kind: "list",
              items: [
                "Each row shows name, code, and any identification number or contact channels you saved.",
                "`Edit details` changes the identification number and contacts. Leaving them blank clears them.",
                "Use the active switch to deactivate, or `Activate` to bring an inactive supplier back.",
                "Inactive suppliers stay on this list but drop out of catalog and purchase-order pickers.",
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Rules the system enforces",
          blocks: [
            {
              kind: "list",
              items: [
                "Supplier codes are unique per organization.",
                "Identification type, identification number, industry, contacts, and each channel (phone, email, webpage) are optional.",
                "A saved contact needs a name or at least one channel. Only one contact can be the main contact.",
                "Creating a supplier requires `suppliers.manage`.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Errors you may see",
          blocks: [
            {
              kind: "errors",
              rows: [
                {
                  code: "DUPLICATE_SUPPLIER_CODE",
                  meaning: "A supplier with that code already exists.",
                  fix: "Use another code, or activate the existing supplier.",
                },
                {
                  code: "AUTHORIZATION_DENIED",
                  meaning: "Your grants do not include `suppliers.manage`.",
                  fix: "Ask an organization administrator for access.",
                },
                {
                  code: "INVALID_SUPPLIER_CONTACT",
                  meaning: "A contact email or webpage is not usable, or more than one contact is marked main.",
                  fix: "Correct the channel, or leave it blank. Mark a single main contact.",
                },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "FAQ",
          blocks: [
            { kind: "subheading", text: "Where did Register supplier go on Catalog?" },
            {
              kind: "p",
              text: "It moved here. Open `Suppliers` from the sidebar, or follow `Register suppliers` from the catalog item form when the list is empty.",
            },
          ],
        },
      ],
      related: ["catalog", "procurement", "receipt-intake"],
      terms: ["supplier", "soft-deactivate"],
    },

    catalog: {
      title: "Catalog",
      summary:
        "Define canonical reference products (including medical attributes such as VFD and withdrawal days), and create the stockable supplier items you order, receive, and consume. Register vendors on `Suppliers` first.",
      audience: "Inventory managers and organization administrators.",
      sections: [
        {
          id: "overview",
          title: "How the catalog is organized",
          blocks: [
            {
              kind: "list",
              items: [
                "**Supplier:** the vendor who sells to you (managed on the `Suppliers` screen).",
                "**Reference product:** the canonical identity of a product — what it is (class, base unit, stage, medical facts). One product can be bought from several suppliers.",
                "**Supplier item (stock SKU):** the stockable, orderable item linked to a reference product, usually a specific supplier's offer (including pack presentation). Purchase orders, receipts, consumption, and stock all use supplier items.",
              ],
            },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "You need the `inventory_manager` role or the `catalog.manage` permission (organization administrators always have it).",
                "Units of measure must exist. If the `Base UoM` list says `No units configured`, an organization administrator must seed or create units in `Admin console → Units of measure` (`Open UoM catalog` link).",
                "Register vendors on `Suppliers` (`suppliers.manage`) before attaching them to items.",
              ],
            },
            { kind: "p", text: "Recommended order: register suppliers → create reference products → create supplier items." },
          ],
        },
        {
          id: "products",
          title: "Create a reference product",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Code", required: false, text: "Product code. Leave empty for an 8-hex code. Also used to generate supplier-item codes." },
                { name: "Name", required: true, text: "Product name." },
                { name: "Class", required: true, text: "`Supply`, `Feed ingredient`, or `Medical product`. Medical unlocks the medical fields. The class cannot be changed later." },
                { name: "Base UoM", required: true, text: "The stockkeeping unit from the UoM catalog, shown as `code (type) — name`. Every ledger quantity for this product is in this unit." },
                { name: "Stage applicability", required: false, text: "Production stage: `Ambos (both)`, `Ceba`, or `Cria`." },
                { name: "Characteristics", required: false, text: "Free-text description of the product (composition, form, traits). Applies to all item classes." },
                { name: "How to apply", required: false, text: "Usage or application instructions." },
                { name: "Warnings", required: false, text: "Safety, handling, or other caution notes." },
              ],
            },
            { kind: "p", text: "Click `Create product`. You see `Reference product created.`" },
          ],
        },
        {
          id: "medical",
          title: "Medical product fields",
          blocks: [
            { kind: "p", text: "Shown only when `Class` is `Medical product`." },
            {
              kind: "fields",
              rows: [
                { name: "Active ingredient", required: false, text: "Principle active (searchable)." },
                { name: "Requires VFD", required: false, text: "Tick when a veterinarian's written authorization (VFD) is legally required. Consume will then demand an explicit VFD on every line for this product — it is never picked automatically." },
                { name: "Withdrawal days", required: false, text: "Minimum days after the last dose before animals may ship. Whole number, 0 or more. Used by withdrawal clearance in Compliance." },
                { name: "Storage condition", required: false, text: "`Ambient`, `Refrigerated`, or `Frozen`." },
                { name: "Controlled schedule (optional)", required: false, text: "Controlled-substance schedule label, if applicable. Leave empty when not applicable." },
              ],
            },
            {
              kind: "note",
              tone: "warn",
              text: "Medical lots must have an expiry date when they are received in Procurement.",
            },
          ],
        },
        {
          id: "items",
          title: "Create a supplier item (stock SKU)",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Reference product", required: true, text: "The canonical product this item represents." },
                { name: "Presentation", required: false, text: "Pack quantity as a number; the selected product's base UoM symbol is shown beside the field (stored as e.g. `100 ml`). Different suppliers can offer different pack sizes." },
                { name: "Supplier", required: false, text: "Preferred supplier for this item. Register it on `Suppliers` if missing." },
                { name: "Supplier SKU", required: false, text: "The vendor's product code from the invoice." },
                { name: "Code", required: false, text: "Item code. Leave blank to use the product code plus 8 random hex characters (for example `CORN-1a2b3c4d`)." },
              ],
            },
            { kind: "p", text: "Click `Create item`. You see `Supplier item created.` The item inherits the product's class and base unit; presentation is set on the item." },
          ],
        },
        {
          id: "lists",
          title: "Product and item lists",
          blocks: [
            {
              kind: "list",
              items: [
                "`Reference products` lists each product with edit (pencil) and an active switch. Rows show which of characteristics / how to apply / warnings are set. Edit opens an inline form for name, stage, descriptive text, and medical fields. Code, class, and base UoM stay fixed. Soft-deactivate keeps history; inactive products stay visible with an `Inactive` badge.",
                "`Supplier items / stock SKUs` shows code, reference product, and supplier, with `View` (detail page) and `Deactivate`.",
                "`Deactivate` on an item retires it for new work but keeps history and stock. Deactivated items no longer appear in this list.",
              ],
            },
          ],
        },
        {
          id: "item-detail",
          title: "Item detail page",
          blocks: [
            {
              kind: "p",
              text: "`View` opens `/catalog/items/<id>`. It shows code, class, base UoM, status, and any presentation, stage, supplier SKU, unit price, active ingredient, VFD requirement, withdrawal days, and storage condition.",
            },
            {
              kind: "list",
              items: [
                "`Balance for this item` opens the Dashboard balance report filtered to this item.",
                "`Back to catalog` returns to the list; `Balance` opens the Dashboard.",
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Rules the system enforces",
          blocks: [
            {
              kind: "list",
              items: [
                "An item takes its class from its reference product, and the class is fixed. To reclassify, create a new reference product with the right class, register a new item under it, and deactivate the old item.",
                "Items are never deleted, so history keeps a stable identity.",
                "Quantities must use a unit of the same type as the base unit. If the base unit is a dose unit, you cannot consume in kg or L.",
                "Codes are unique per organization for suppliers, products, and items.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Messages and how to fix them",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "DUPLICATE_INVENTORY_ITEM_CODE", meaning: "An item with that code already exists.", fix: "Use a different code, or leave it blank to generate one." },
                { code: "DUPLICATE_REFERENCE_PRODUCT_CODE", meaning: "A product with that code already exists.", fix: "Use a different code." },
                { code: "DUPLICATE_REFERENCE_PRODUCT_NAME", meaning: "A product with that name already exists (case-insensitive, including inactive).", fix: "Use a different exact name." },
                { code: "DUPLICATE_SUPPLIER_CODE", meaning: "A supplier with that code already exists.", fix: "Use a different code, or select the existing supplier." },
                { code: "UOM_UNKNOWN / UOM_INACTIVE", meaning: "The unit is not in the UoM catalog, or it was deactivated.", fix: "Ask an organization administrator to create or reactivate it in `Units of measure`." },
                { code: "MEDICAL_ATTRIBUTES_REQUIRED", meaning: "A medical product is missing required medical facts.", fix: "Fill the medical fields and submit again." },
                { code: "INVALID_STORAGE_CONDITION / INVALID_STAGE_APPLICABILITY / INVALID_ITEM_CLASS", meaning: "A value is outside the allowed options.", fix: "Pick a value from the list." },
                { code: "REFERENCE_PRODUCT_NOT_FOUND", meaning: "The selected product no longer exists.", fix: "Reload and select again." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            { kind: "subheading", text: "Why two levels (product and item)?" },
            { kind: "p", text: "The same medicine can be bought from several suppliers in different packs. The reference product keeps one identity for reporting and compliance; each supplier item is what you actually stock." },
          ],
        },
      ],
      related: ["suppliers", "admin", "procurement", "consume", "compliance", "feed-mill"],
      terms: ["reference-product", "inventory-item", "item-class", "supplier", "supplier-sku", "base-uom", "uom", "uom-type", "presentation", "stage-applicability", "characteristics", "how-to-apply", "warnings", "active-ingredient", "medical-product", "vfd", "withdrawal-period", "storage-condition", "controlled-schedule", "soft-deactivate"],
    },

    consume: {
      title: "Consume",
      summary:
        "Record feed, medicine, and supply usage from the bin at your working location. Several products can be consumed in one submit; controlled medicines require an explicit VFD.",
      audience: "Inventory managers and barn staff with the `stock.consume` permission.",
      sections: [
        {
          id: "overview",
          title: "What Consume does",
          blocks: [
            {
              kind: "p",
              text: "Consume writes negative ledger movements that reduce stock at the working bin. One submit can include several product lines. Either every line succeeds or nothing is written.",
            },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "You need `inventory_manager` or the `stock.consume` permission at the site.",
                "Choose a working location in the header. Until you do, the screen shows `Select a barn (or bin) in the location header first.` and the button is disabled.",
                "The products must have stock in that bin (received through Procurement or transferred in).",
                "For products marked `Requires VFD`, a valid VFD must exist in Compliance.",
              ],
            },
          ],
        },
        {
          id: "modes",
          title: "FEFO mode and lot mode",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "Consume by FEFO", text: "Default. The system picks lots automatically: earliest expiry first, and for equal expiry the oldest receipt first. Lots with no expiry date are used last. One line may draw from several lots." },
                { status: "Consume by purchased lot", text: "When an organization administrator turns `Consume by FEFO` off. Each line must name the purchased lot to draw from, and it will not spill into other lots." },
              ],
            },
            { kind: "p", text: "The page title tells you which mode is active." },
          ],
        },
        {
          id: "screen",
          title: "Screen fields",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Bin", required: true, text: "Shown at the top; it is the working location's bin." },
                { name: "Occurred at (optional)", required: false, text: "When the usage happened. Blank = now (server time, UTC). Matters for VFD validity, which is checked at this time." },
                { name: "Item", required: true, text: "The product, shown as `code — name`." },
                { name: "Purchased lot (required)", required: true, text: "Lot mode only. Lists the lots on hand for this item in the bin. `No lots on hand for this item in the selected bin.` means nothing to draw from." },
                { name: "Quantity", required: true, text: "Greater than zero." },
                { name: "UoM", required: true, text: "Defaults to the item's base unit; only units of the same type are offered." },
                { name: "VFD (required)", required: true, text: "Shown only for products that require a VFD. Pick the VFD, shown as `authorization code v<version>`." },
              ],
            },
            { kind: "p", text: "`Add product` adds a line; `Remove` deletes a line (when there is more than one). `Consume all lines` submits." },
          ],
        },
        {
          id: "steps",
          title: "Step by step: record consumption",
          blocks: [
            {
              kind: "steps",
              items: [
                "Set the working location to the barn or bin you are drawing from.",
                "Open `Consume`.",
                "Optionally set `Occurred at` if you are recording past usage.",
                "On `Line 1`, choose the item, enter quantity and unit. In lot mode, choose the purchased lot. For VFD products, choose the VFD.",
                "Click `Add product` for each further product.",
                "Click `Consume all lines` and confirm the summary in the dialog.",
                "The green message shows how many ledger legs were written and lists the `txn` ids. Keep them if you might need a correction.",
              ],
            },
          ],
        },
        {
          id: "vfd",
          title: "Consuming VFD-controlled medicine",
          blocks: [
            {
              kind: "list",
              items: [
                "A VFD is never chosen for you, even when only one exists. You must select it on each line.",
                "The VFD must be for the same medical item, not revoked, and valid at `Occurred at`.",
                "The unit you consume in must match the VFD's dose unit.",
                "The total consumed under a VFD cannot exceed its dose limit. Reaching the limit exactly is allowed.",
                "The list shows every VFD in your organization, not only the ones for this product. Pick one issued for this product and valid at `Occurred at`; any other is rejected with `VFD_NOT_APPLICABLE`. If none applies, use the `Issue one` link to go to Compliance.",
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Rules the system enforces",
          blocks: [
            {
              kind: "list",
              items: [
                "Stock can never go negative. If the bin does not have enough, nothing is written.",
                "Concurrent consumers are serialized, so two people cannot over-draw the same lot.",
                "Consumption cannot be edited. To undo a mistake, reverse it in `Ledger corrections` using the `txn` id, then consume again with the right values.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Messages and how to fix them",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "INSUFFICIENT_STOCK", meaning: "The bin does not hold enough of that item.", fix: "Check the working location and quantity; receive or transfer stock in first." },
                { code: "VFD_AUTHORIZATION_REQUIRED", meaning: "The product requires a VFD and none was selected.", fix: "Select a VFD on that line, or issue one in Compliance (`Open Compliance to issue or select a VFD`)." },
                { code: "VFD_NOT_APPLICABLE", meaning: "The VFD is revoked, expired, not yet valid at `Occurred at`, or for another product.", fix: "Pick a VFD valid for this product at that time, or ask the veterinarian for a new one." },
                { code: "DOSE_LIMIT_EXCEEDED", meaning: "This quantity would push the VFD past its dose limit.", fix: "Reduce the quantity or have the veterinarian issue an amended VFD." },
                { code: "DOSE_UOM_MISMATCH", meaning: "The consume unit differs from the VFD's dose unit.", fix: "Consume in the VFD's dose unit." },
                { code: "EXPLICIT_LOT_REQUIRED", meaning: "FEFO is off, so a lot must be chosen.", fix: "Choose the purchased lot on each line." },
                { code: "EXPLICIT_LOT_NOT_ALLOWED", meaning: "FEFO is on, so lots are picked automatically.", fix: "Reload the page; the setting changed." },
                { code: "UOM_TYPE_MISMATCH", meaning: "The unit's type differs from the item's base unit.", fix: "Pick a unit of the same type." },
                { code: "IDEMPOTENCY_KEY_CONFLICT", meaning: "The form was resent with changed data.", fix: "Submit again; a fresh submit key is created automatically." },
                { code: "FORBIDDEN", meaning: "No consume permission at this site.", fix: "Switch working location or ask for a grant." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            { kind: "subheading", text: "Can I record waste here?" },
            { kind: "p", text: "This screen records consumption. Waste is a separate movement type that this workbench does not yet record." },
            { kind: "subheading", text: "Which lot was used in FEFO mode?" },
            { kind: "p", text: "Search the `txn` id in the header search or in Ledger corrections to see the lot of each leg." },
          ],
        },
      ],
      related: ["compliance", "ledger", "procurement", "dashboard"],
      terms: ["consumption", "fefo", "lot", "expiry-date", "vfd", "dose-limit", "working-location", "ledger-transaction", "txn-id", "uom-type"],
    },

    procurement: {
      title: "Procurement",
      summary:
        "Raise purchase requests, approve them, convert them into purchase orders, confirm orders, attach supplier invoices, and receive goods into stock. Receiving here is the only way stock enters a bin.",
      audience: "Inventory managers, approvers, and users with the isolated purchase-request, purchase-order, or receive roles.",
      sections: [
        {
          id: "overview",
          title: "The purchasing flow",
          blocks: [
            {
              kind: "steps",
              items: [
                "A worker raises a **request** for what the barn needs (no supplier or price).",
                "An approver **approves** or **rejects** it.",
                "An order user **converts** the approved request into a **purchase order** (PO), adding supplier, PO number, and prices — or creates a PO directly.",
                "The order user **confirms** the PO, making its lines available for arrival.",
                "When goods arrive, a receiver **receives** each PO line into the working bin. This creates a lot and a positive ledger movement.",
              ],
            },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "Choose a working location (site and barn). The site is the farm the order is for; the barn or bin is where goods arrive.",
                "Suppliers and supplier items must exist in the Catalog.",
                "Your permissions are checked at the working location's site, so tabs can change when you switch farms.",
              ],
            },
          ],
        },
        {
          id: "tabs",
          title: "Tabs and who sees them",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "Requests", text: "Shown with `procurement.requests` or `procurement.approve`. URL: `/procurement?tab=requests`." },
                { status: "Orders", text: "Shown with `procurement.orders`. URL: `/procurement`." },
                { status: "Receive at site", text: "Shown with `procurement.receive`. URL: `/procurement?tab=receive`." },
              ],
            },
            { kind: "p", text: "If you open a tab you cannot use, the page switches to the first tab you can." },
          ],
        },
        {
          id: "requests",
          access: MODULE_ACCESS.procurementRequests,
          title: "Requests: raise and decide",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Request for site", required: true, text: "Taken from the working location. Select one in the header first." },
                { name: "Product", required: true, text: "Canonical product needed at the barn (not a supplier SKU)." },
                { name: "Qty requested", required: true, text: "Quantity in the product's base unit." },
                { name: "UoM (from product)", required: true, text: "Read-only: the product's base unit." },
                { name: "Note (optional)", required: false, text: "Context for the approver, e.g. barn shortage or animal group." },
              ],
            },
            { kind: "p", text: "Click `Submit request`. It appears in the `Request inbox` as `draft`." },
            {
              kind: "list",
              items: [
                "`Status filter`: `Awaiting approval` (draft), `Ready for PO` (approved), or `Rejected / cancelled / converted`.",
                "Each request shows its short id, status, version (`v1`, `v2`…), number of lines, and note, followed by its lines.",
                "`Approve` / `Reject`: drafts only, for users with `procurement.approve`.",
                "`Cancel`: draft or approved requests.",
                "`Convert to PO`: approved requests, for users with `procurement.orders`.",
              ],
            },
          ],
        },
        {
          id: "convert",
          access: MODULE_ACCESS.procurementOrders,
          title: "Convert an approved request to a PO",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Supplier", required: true, text: "Vendor who will fulfill the order. Filters suggested supplier items." },
                { name: "PO number", required: true, text: "Your PO reference. Must be unique in the organization." },
                { name: "Supplier invoice ref", required: false, text: "Invoice number from the supplier document, e.g. `BIO 20267`." },
                { name: "Receipts / invoices", required: false, text: "Files to attach (see Attachments)." },
                { name: "Currency", required: true, text: "ISO currency for all lines." },
                { name: "Supplier item · L<n>", required: true, text: "Suggested SKU for the requested product and supplier; pick another matching item if needed." },
                { name: "Unit cost · L<n>", required: true, text: "One price per request line." },
              ],
            },
            { kind: "p", text: "Click `Create PO from request`. The request becomes `converted` and a new PO appears in `Orders` as `DRAFT`. Confirm it there before receiving." },
          ],
        },
        {
          id: "orders",
          access: MODULE_ACCESS.procurementOrders,
          title: "Orders: create, confirm, cancel",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Supplier", required: true, text: "Vendor. If the list is empty, use `Register suppliers` on the `Suppliers` screen." },
                { name: "Order for site", required: true, text: "On create, taken from the working location. On a draft order's detail you can change it with `Change site` until an approver confirms the order." },
                { name: "PO number", required: true, text: "Unique PO reference." },
                { name: "Supplier invoice ref", required: false, text: "Invoice number, if known." },
                { name: "Receipts / invoices", required: false, text: "Files to attach." },
                { name: "Item", required: true, text: "The supplier item ordered." },
                { name: "Qty ordered", required: true, text: "Quantity in the unit below." },
                { name: "UoM", required: true, text: "Unit of the line." },
                { name: "Unit cost", required: true, text: "Price per unit." },
                { name: "Currency", required: true, text: "ISO currency." },
              ],
            },
            {
              kind: "list",
              items: [
                "`Create PO` saves a `DRAFT` order with one line.",
                "`Confirm` (drafts only) makes the lines receivable. A confirmed PO cannot be confirmed again.",
                "`Cancel line` (drafts only) cancels one line.",
                "`Cancel PO` is offered for draft or confirmed orders where nothing has been received yet.",
                "The order-sheet icon opens the order detail. There, while the order is still a draft, you can correct `Order for site` and the purchase date. After confirm, the site is fixed.",
                "The arrival icon jumps to the Receive tab for confirmed orders, and it is hidden when Receiving at site is turned off. In that case confirming an order receives every line at its site automatically, with the ordered quantity and cost, into the barn chosen in receipt intake (or the site's first default bin) and without an expiry date.",
                "Each line shows `L<n> · item · received/ordered unit · line status`.",
              ],
            },
          ],
        },
        {
          id: "attachments",
          access: MODULE_ACCESS.procurementOrders,
          title: "Attaching supplier receipts and invoices",
          blocks: [
            {
              kind: "list",
              items: [
                "Accepted: PDF, JPEG, PNG, or WebP, up to 10 MB each. Several files at once are allowed.",
                "Attach while creating or converting a PO, or later with `Attach receipt` on the order in the list.",
                "`Open` shows a file; `Remove` deletes the attachment.",
                "If the PO saves but an upload fails, you see `The purchase order was saved, but a receipt failed to upload.` Attach it again from the list.",
              ],
            },
          ],
        },
        {
          id: "receive",
          access: MODULE_ACCESS.procurementReceive,
          title: "Receive at site",
          blocks: [
            { kind: "p", text: "`Arrival location` shows the site and bin from the header. Change the working location to receive into another barn or bin of the same farm." },
            {
              kind: "fields",
              rows: [
                { name: "Confirmed PO line", required: true, text: "Shown as `<PO number> L<n> · item · received/ordered`, for example `PO-1001 L1 · CORN · 0/500`. Only lines of confirmed, non-cancelled POs appear." },
                { name: "Quantity", required: true, text: "Quantity arriving now. Partial and repeated receipts are normal." },
                { name: "UoM", required: false, text: "Blank uses the line's unit." },
                { name: "Unit cost (defaults from line)", required: false, text: "The actual cost on arrival. Blank uses the line's price." },
                { name: "Currency", required: false, text: "Starts at `USD`; it does not follow the PO line. Change it if the line is priced in another currency." },
                { name: "Lot code (optional — 8-hex if empty)", required: false, text: "Supplier batch code. Blank generates an 8-hex code." },
                { name: "Expiry date", required: false, text: "Required for medical products; strongly recommended for anything perishable. Drives FEFO and expiry alerts." },
              ],
            },
            {
              kind: "p",
              text: "Click `Receive lot`. In one step the system creates the lot, records the receipt with its actual cost, and adds a positive ledger movement. The message shows the `txn` id.",
            },
          ],
        },
        {
          id: "statuses",
          title: "Statuses",
          blocks: [
            { kind: "subheading", text: "Purchase request" },
            {
              kind: "statuses",
              rows: [
                { status: "draft", text: "Awaiting approval." },
                { status: "approved", text: "Ready to convert into a PO." },
                { status: "rejected", text: "Declined by an approver. Final." },
                { status: "cancelled", text: "Withdrawn. Final." },
                { status: "converted", text: "Turned into a PO. Final." },
              ],
            },
            { kind: "subheading", text: "Purchase order (calculated, never typed)" },
            {
              kind: "statuses",
              rows: [
                { status: "DRAFT", text: "Editable; lines not yet receivable." },
                { status: "CONFIRMED", text: "Lines can be received; nothing received yet." },
                { status: "PARTIALLY_RECEIVED", text: "Some open lines are partly or fully received." },
                { status: "FULLY_RECEIVED", text: "Every open line is complete. Cancelled lines are ignored." },
                { status: "CANCELLED", text: "The PO was cancelled; its lines are cancelled too and can no longer be received. Final." },
              ],
            },
            { kind: "subheading", text: "PO line" },
            {
              kind: "statuses",
              rows: [
                { status: "UNRECEIVED", text: "Nothing received." },
                { status: "PARTIALLY_RECEIVED", text: "Less than ordered received." },
                { status: "FULLY_RECEIVED", text: "Exactly the ordered quantity received." },
                { status: "OVER_RECEIVED", text: "More than ordered received. Allowed, but flagged." },
                { status: "CANCELLED", text: "Line cancelled; it is ignored for progress." },
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Rules the system enforces",
          blocks: [
            {
              kind: "list",
              items: [
                "Stock enters only through a PO-line receipt. There are no off-PO receipts.",
                "Over-receipt is accepted and flagged as `OVER_RECEIVED`, never silently clamped.",
                "The receiving bin must belong to the PO's destination site.",
                "Receipt cost is captured at arrival and kept as it was, even if prices change later.",
                "Request decisions use versions. If someone else decided first, you get `STALE_VERSION`; reload and try again.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Messages and how to fix them",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "DUPLICATE_PO_NUMBER", meaning: "That PO number is already used.", fix: "Enter a different PO number." },
                { code: "PO_ALREADY_CONFIRMED", meaning: "The PO is already confirmed.", fix: "Reload the list." },
                { code: "PO_NOT_CONFIRMED", meaning: "You tried to receive a line of an unconfirmed PO.", fix: "Confirm the PO in Orders first." },
                { code: "PO_LINE_CANCELLED", meaning: "That line was cancelled.", fix: "Pick another line or create a new PO." },
                { code: "PURCHASE_ORDER_CANCEL_CONFLICT", meaning: "The PO cannot be cancelled, usually because something was received.", fix: "Reverse the receipts in Ledger corrections if they were wrong; otherwise keep the PO." },
                { code: "PURCHASE_ORDER_ALREADY_CANCELLED", meaning: "The PO was already cancelled.", fix: "Reload the list." },
                { code: "RECEIVE_BIN_OUTSIDE_DESTINATION_SITE", meaning: "The working bin is not at the PO's farm.", fix: "Switch the working location to a barn or bin of the PO's site." },
                { code: "MEDICAL_LOT_EXPIRY_REQUIRED", meaning: "Medical lots need an expiry date.", fix: "Fill `Expiry date`." },
                { code: "ACTUAL_RECEIPT_COST_REQUIRED", meaning: "No actual cost was available for the receipt.", fix: "Enter `Unit cost` and `Currency`." },
                { code: "PURCHASE_REQUEST_NOT_APPROVED", meaning: "Only approved requests can be converted.", fix: "Approve it first, or reload." },
                { code: "PURCHASE_REQUEST_STATE_CONFLICT", meaning: "The request is no longer in a state that allows this action.", fix: "Reload the inbox." },
                { code: "STALE_VERSION", meaning: "Someone changed the request after you loaded it.", fix: "Reload and decide again." },
                { code: "ATTACHMENT_INVALID", meaning: "File type or size not accepted.", fix: "Use PDF, JPEG, PNG, or WebP up to 10 MB." },
                { code: "ATTACHMENT_NOT_FOUND", meaning: "The attachment was already removed.", fix: "Refresh the order list." },
                { code: "FORBIDDEN", meaning: "Your role at this site does not cover this tab or action.", fix: "Switch working location or ask for the right procurement role." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            { kind: "subheading", text: "I see no lines on `Receive at site`." },
            { kind: "p", text: "`No confirmed lines to receive. Confirm a PO on the Orders tab first.` means no PO for this farm is confirmed. Confirm one on the Orders tab, and check that the working location is on the PO's site." },
            { kind: "subheading", text: "How do I add a second line to a PO?" },
            { kind: "p", text: "Not from the screen. The request and PO forms each save a single line. For several items, create one PO per item." },
          ],
        },
      ],
      related: ["catalog", "receipt-intake", "replenishment", "ledger", "dashboard"],
      terms: ["purchase-request", "purchase-order", "po-line", "po-receipt", "over-receipt", "receipt-attachment", "supplier-invoice-ref", "lot", "lot-code", "expiry-date", "optimistic-version", "procurement-roles"],
    },

    "receipt-intake": {
      title: "Receipt intake",
      summary:
        "Store a supplier PDF invoice as evidence, see what the system extracted from it, and track the import's state. This screen never changes stock.",
      audience: "Inventory managers and users with the `receipts.intake` permission.",
      sections: [
        {
          id: "overview",
          title: "What Receipt intake does",
          blocks: [
            {
              kind: "p",
              text: "You choose the supplier, site, and barn, then upload the original supplier PDF. The file is kept unchanged as evidence (with its SHA-256 fingerprint) and a background worker reads it. Stock is only ever added through `Procurement → Receive at site`.",
            },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "You need `inventory_manager` or `receipts.intake`.",
                "The supplier must be registered in the Catalog. The `Load receipt` button stays disabled until at least one supplier exists.",
                "The site and barn must be active.",
              ],
            },
          ],
        },
        {
          id: "steps",
          title: "Step by step: keep a PDF",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Supplier", required: true, text: "Supplier on the invoice. A name printed on the PDF does not replace this choice." },
                { name: "Site", required: true, text: "Farm that will own the eventual purchase order." },
                { name: "Barn", required: true, text: "Barn context for receiving. The first active barn is preselected. A bin is chosen later, during review." },
                { name: "Supplier PDF", required: true, text: "One PDF, at most 10 MB and 40 pages." },
              ],
            },
            {
              kind: "steps",
              items: [
                "Fill the four fields.",
                "Click `Load receipt`. The button shows `Saving…`.",
                "The `Stored evidence` and `Original PDF` panels appear. While the state is `extracting` the screen refreshes itself every couple of seconds (`Reading the PDF. Stock is not updated.`).",
                "When the state is needs review, the person who stored the PDF checks the evidence and clicks `Load purchase order`. That opens one unconfirmed order, pending review under Procurement → Orders. Finishing the read does not create the order, and stock does not change.",
              ],
            },
          ],
        },
        {
          id: "result",
          title: "Reading the result",
          blocks: [
            {
              kind: "list",
              items: [
                "`State`: where the import is (see States).",
                "File name, `Pages`, and `SHA-256` fingerprint of the stored original.",
                "`Invoice numbers` found in the document.",
                "`Blocking codes`: reasons review is blocked, with `Review stays blocked until the page or invoice boundary is clear.`",
                "`Extracted lines`: raw text lines, prefixed with their page (`p1`, `p2`…).",
                "`Totals`: amounts found, with their labels.",
                "`Original PDF`: an in-page preview of the stored file.",
                "`Load purchase order`: only for the person who stored the receipt, while the state is needs review and extraction is not blocked. The order stays pending review.",
                "`Cancel import`: while the import is uploaded, needs review, failed, or pending approval and the order is still unconfirmed. Cancelling withdraws that draft order and deletes the stored PDF, so the same file can be uploaded again.",
                "`Change supplier`: while the receipt is in review or pending approval and the order is not yet approved. The draft order moves to the supplier you choose, and lines already on it are cleared.",
                "`Change site`: in the same states, pick another site and barn and click `Change site`. Updates the receipt and its linked draft order. After an approver confirms the order, site and barn are fixed.",
              ],
            },
          ],
        },
        {
          id: "states",
          title: "Import states",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "uploaded", text: "PDF stored; extraction is queued." },
                { status: "extracting", text: "A worker is reading the PDF." },
                { status: "needs_review", text: "Extraction finished. The person who stored the receipt can load the purchase order; it stays pending review." },
                { status: "pending_approval", text: "The purchase order was loaded and is waiting for approval under Procurement → Orders. The PDF stays here." },
                { status: "approved_for_apply", text: "The purchase order was approved. The receipt stays as evidence." },
                { status: "finalized", text: "Closed. Final. Not reachable from this screen yet." },
                { status: "failed", text: "Extraction failed. On this screen you can cancel it; retrying is not offered here." },
                { status: "cancelled", text: "Removed by the person who stored it. The PDF and the import records are deleted." },
                { status: "cancelled_by_approver", text: "The approver cancelled the purchase order. The receipt and its PDF stay. The uploader (or an admin) can click `Reload and re-read` to re-parse the PDF." },
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Rules the system enforces",
          blocks: [
            {
              kind: "list",
              items: [
                "Nothing here changes stock, lots, or the ledger.",
                "The purchase order opens only when the person who stored the receipt clicks `Load purchase order`. It stays unconfirmed.",
                "Site, barn, and supplier can be corrected while the import is in review or pending approval; after an approver confirms the PO, they are fixed.",
                "The original file is kept as uploaded; the same document cannot be stored twice while that import exists.",
                "Cancelling an import withdraws an order that is still unconfirmed and deletes the PDF. A confirmed order stays, and so does its receipt. The system keeps a record of who cancelled it and which file it was.",
                "When an approver cancels the purchase order, the receipt stays listed as cancelled by the approver and the PDF is kept. `Reload and re-read` revives the draft order and re-parses the PDF before review.",
                "If attaching the PDF fails, the empty draft is deleted automatically.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Messages and how to fix them",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "That PDF is larger than 10 MB.", meaning: "Checked in the browser before upload.", fix: "Compress or split the PDF." },
                { code: "RECEIPT_PDF_INVALID", meaning: "The file is not a readable PDF, or exceeds the page limit.", fix: "Re-export the PDF (at most 40 pages) and try again." },
                { code: "DUPLICATE_RECEIPT_DOCUMENT", meaning: "This exact document was already stored.", fix: "Find the existing import instead of uploading again." },
                { code: "RECEIPT_IMPORT_ILLEGAL_TRANSITION / RECEIPT_IMPORT_STATE_CONFLICT", meaning: "The import is no longer in a state that allows this action (for example cancelling a finalized import).", fix: "Reload to see the current state." },
                { code: "RECEIPT_IMPORT_BLOCKED", meaning: "Review is blocked by the codes listed.", fix: "Resolve the page or invoice boundary issue, or cancel and upload a clean PDF." },
                { code: "SUPPLIER_NOT_FOUND", meaning: "The selected supplier no longer exists.", fix: "Reload and pick again." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            { kind: "subheading", text: "I kept the PDF — why didn't stock go up?" },
            { kind: "p", text: "By design. Receipt intake is evidence only. Receive the goods against a confirmed PO line in Procurement." },
          ],
        },
      ],
      related: ["procurement", "catalog"],
      terms: ["receipt-import", "supplier", "supplier-invoice-ref", "po-receipt"],
    },

    transfers: {
      title: "Transfers",
      summary:
        "Move an entire lot from one bin to another in two steps — initiate, then complete — producing exactly two matching ledger movements.",
      audience: "Inventory managers and users with `transfers.manage`.",
      sections: [
        {
          id: "overview",
          title: "What Transfers does",
          blocks: [
            {
              kind: "p",
              text: "A transfer relocates a whole lot. Initiating writes nothing to the ledger. Completing writes two legs in one step — `transfer_out` at the source and `transfer_in` at the destination, same item, lot, and quantity — and moves the lot to the destination bin.",
            },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "You need `inventory_manager` or `transfers.manage`, and the Transfers module must be enabled for your organization.",
                "You need the lot id (UUID) of the lot to move, from its receipt or from a ledger search result.",
                "Optionally set the working location to the source bin; it becomes the default `Source bin`.",
              ],
            },
          ],
        },
        {
          id: "screen",
          title: "Screen fields",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Item", required: true, text: "The lot's item." },
                { name: "Lot id", required: true, text: "Full UUID of the lot to move." },
                { name: "Source bin", required: false, text: "Where the lot is now; defaults to the working location. Bins are shown as `site/barn/pen/bin` codes." },
                { name: "Destination bin", required: true, text: "Where it goes. Must be different from the source." },
                { name: "Quantity", required: true, text: "Must equal the lot's entire on-hand quantity at the source." },
                { name: "UoM", required: true, text: "Unit of the quantity." },
                { name: "Initiated at (optional)", required: false, text: "Blank = now (UTC)." },
              ],
            },
          ],
        },
        {
          id: "steps",
          title: "Step by step: move a lot",
          blocks: [
            {
              kind: "steps",
              items: [
                "Fill the form and click `Initiate`. You see `Transfer initiated.` and the transfer appears in the list as `initiated`.",
                "When the goods have physically moved, click `Complete` on that transfer.",
                "The message shows the `out` and `in` txn ids, and the list shows them under the transfer.",
                "If the move will not happen, click `Cancel` instead. Nothing is written to the ledger.",
              ],
            },
          ],
        },
        {
          id: "statuses",
          title: "Statuses",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "initiated", text: "Planned; no stock has moved and the lot is not reserved. Can be completed or cancelled." },
                { status: "completed", text: "Two legs written; the lot now lives at the destination. Final." },
                { status: "cancelled", text: "Abandoned; nothing written. Final." },
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Rules the system enforces",
          blocks: [
            {
              kind: "list",
              items: [
                "Whole lots only: the quantity must equal everything the lot holds at the source, both when you initiate and when you complete.",
                "Initiating does not hold the stock. If someone consumes from the lot before you complete, `Complete` fails; cancel and initiate again with the new quantity.",
                "A lot can have only one `initiated` transfer at a time.",
                "Source and destination must differ.",
                "Only `initiated` transfers can be completed or cancelled.",
                "Completing is safe to retry: a repeated complete returns the same result and never writes a second pair of legs.",
                "To undo a completed transfer, create a new transfer back to the original bin.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Messages and how to fix them",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "FULL_LOT_TRANSFER_REQUIRED", meaning: "The quantity differs from the lot's on-hand at the source.", fix: "Enter the lot's full on-hand quantity." },
                { code: "SAME_BIN_TRANSFER", meaning: "Source and destination are the same bin.", fix: "Pick a different destination." },
                { code: "INSUFFICIENT_STOCK", meaning: "The lot holds less at the source than the transfer needs, often because some of it was consumed after the transfer was initiated.", fix: "Cancel the transfer and initiate a new one with the lot's current quantity." },
                { code: "TRANSFER_STATE_CONFLICT", meaning: "The transfer is already completed or cancelled, or this lot already has an initiated transfer.", fix: "Reload the list; complete or cancel the open transfer first." },
                { code: "TRANSFER_NOT_FOUND", meaning: "No transfer with that id; or, when initiating, the lot does not exist, belongs to another product, or is not at the source bin.", fix: "Reload the list, and check the product, lot, and source bin." },
                { code: "MODULE_DISABLED", meaning: "Transfers is switched off for the organization.", fix: "Ask an organization administrator to enable it." },
                { code: "FORBIDDEN", meaning: "No transfer permission at that site.", fix: "Ask for a grant at the source and destination sites." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            { kind: "subheading", text: "Can I move half a lot?" },
            { kind: "p", text: "Not in this version. Transfers always move the entire lot." },
          ],
        },
      ],
      related: ["locations", "ledger", "consume"],
      terms: ["transfer", "transfer-legs", "lot", "bin", "uuid"],
    },

    ledger: {
      title: "Ledger corrections",
      summary:
        "Reverse wrong stock movements, correct purchase-order and transfer metadata, and review the audit trail. Original ledger rows stay visible and unchanged.",
      audience: "Inventory managers and users with `ledger.correct`.",
      sections: [
        {
          id: "overview",
          title: "Why corrections instead of edits",
          blocks: [
            {
              kind: "p",
              text: "Ledger rows are permanent. To fix a mistaken movement you post a correction: a new `adjustment` that fully reverses the original and stays linked to it. Stock is recalculated automatically. Then record the movement again with the right values. The same `ledger.correct` permission also covers PO header/line metadata, transfer metadata, and the Audit history tab.",
            },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "You need `inventory_manager` or a custom role with `ledger.correct`, and the module must be enabled for your organization.",
                "Know which movement or document is wrong: item, lot, bin, PO/transfer id, who recorded it, or its `txn` id.",
              ],
            },
          ],
        },
        {
          id: "search",
          title: "Finding the original movement",
          blocks: [
            {
              kind: "list",
              items: [
                "Type into `Search ledger movements`. Keywords stack, for example `consume FEED jordan@`, `lot L-FEED`, `transfer BIN1`.",
                "Movement words: `receive`, `consume`, `transfer`, `waste`, `adjust`.",
                "Paste a full txn UUID for an exact match.",
                "Each result shows type · item · quantity and unit · bin · lot · who recorded it · when.",
                "Grayed results marked `Already corrected — pick another row` cannot be picked.",
                "`Paste a txn UUID instead` opens a manual id field when you already have the UUID.",
              ],
            },
          ],
        },
        {
          id: "steps",
          title: "Step by step: post a correction",
          blocks: [
            {
              kind: "steps",
              items: [
                "Search and click the wrong movement. It appears under `Selected original` with its full id. Use `Clear` to pick another.",
                "Check it carefully — a correction reverses the whole quantity.",
                "Click `Post linked correction`.",
                "The result panel shows `original txn`, `correction txn`, and the reversed `qty`.",
                "Go back to the original module and record the movement correctly (for example Consume with the right quantity).",
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Rules the system enforces",
          blocks: [
            {
              kind: "list",
              items: [
                "Full reversal only — no partial corrections.",
                "One correction per original movement.",
                "Corrections never edit or delete the original.",
                "Correcting a VFD consumption also restores that VFD's dose headroom, because the reversal carries the same VFD evidence.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Messages and how to fix them",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "Original movement required", meaning: "Nothing was selected or pasted.", fix: "Pick a search result or paste a txn UUID." },
                { code: "LEDGER_TRANSACTION_NOT_FOUND", meaning: "No ledger row with that id in your organization.", fix: "Copy the id again from the receive, consume, or transfer message." },
                { code: "LEDGER_ALREADY_CORRECTED", meaning: "That movement already has a correction.", fix: "Pick a different movement." },
                { code: "CORRECTION_QUANTITY_MISMATCH / LINKED_CORRECTION_REQUIRED", meaning: "The correction must fully reverse the original and stay linked.", fix: "Post it from this screen, which always builds a full linked reversal." },
                { code: "LEDGER_DOMAIN_ERROR", meaning: "The correction cannot be posted, for example `Correction target lot not found`: the original's lot no longer exists.", fix: "Check the lot's current location and stock; contact your inventory manager." },
                { code: "MODULE_DISABLED", meaning: "Ledger corrections is switched off.", fix: "Ask an organization administrator to enable it." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            { kind: "subheading", text: "I corrected the wrong row." },
            { kind: "p", text: "Record the original movement again in its module. A correction cannot itself be undone by another correction of the same original." },
          ],
        },
      ],
      related: ["consume", "procurement", "transfers"],
      terms: ["ledger", "ledger-transaction", "movement-type", "correction", "txn-id", "uuid"],
    },

    replenishment: {
      title: "Replenishment",
      summary:
        "Define stock policies per item and bin, let the system calculate reorder points and raise draft requests when stock is low, then approve, reject, and dispatch them.",
      audience: "Inventory managers (policies, evaluation, dispatch) and approvers (decisions).",
      sections: [
        {
          id: "overview",
          title: "How replenishment works",
          blocks: [
            {
              kind: "steps",
              items: [
                "An inventory manager saves a stock policy for an item at a bin.",
                "The system derives the reorder point: average daily demand × lead time days + safety stock.",
                "Evaluation (hourly in the background, or on demand) compares on-hand with the reorder point and creates a `draft` request when stock is at or below it.",
                "An approver approves or rejects the draft. Nothing is ever approved automatically.",
                "An inventory manager dispatches approved requests.",
              ],
            },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "Policies, evaluation, and dispatch need `inventory_manager` or `replenishment.manage`. Approve and reject need `approver` or `replenishment.approve`.",
                "The module must be enabled for your organization.",
                "Set the working location to the bin the policy is for.",
              ],
            },
          ],
        },
        {
          id: "policy",
          access: MODULE_ACCESS.replenishmentManage,
          title: "Save a stock policy",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Item", required: true, text: "Item the policy applies to." },
                { name: "UoM", required: true, text: "Unit for demand and safety stock." },
                { name: "Avg daily demand", required: true, text: "Average units consumed per day at this bin." },
                { name: "Lead time days", required: true, text: "Days until replenishment arrives (0 or more). Fractions are allowed, e.g. `2.5`." },
                { name: "Safety stock", required: true, text: "Buffer kept above cycle stock while waiting." },
              ],
            },
            {
              kind: "p",
              text: "Click `Save policy`. Saving again for the same item and bin updates the policy. `Active policies` lists each as `item @ bin` with `ROP <n> <unit> · safety <n> · LT <n>d`; inactive policies are marked `inactive`.",
            },
            { kind: "note", tone: "note", text: "The reorder point (ROP) is always calculated and cannot be typed." },
          ],
        },
        {
          id: "evaluate",
          access: MODULE_ACCESS.replenishmentManage,
          title: "Evaluate policies",
          blocks: [
            {
              kind: "p",
              text: "Click `Evaluate policies` to check now. The result reads `Evaluated N policies · created N drafts · skipped N duplicates. Drafts are not auto-approved.` A policy never has more than one open draft at a time, so repeated evaluations skip it.",
            },
          ],
        },
        {
          id: "requests",
          title: "Approve, reject, dispatch",
          blocks: [
            {
              kind: "list",
              items: [
                "Each request shows its short id, status, version, and `Suggest <quantity>`.",
                "`Approve` / `Reject` appear on drafts.",
                "`Dispatch` appears on approved requests.",
                "Dispatch records the decision; create the actual purchase order in Procurement.",
              ],
            },
          ],
        },
        {
          id: "statuses",
          title: "Statuses",
          blocks: [
            {
              kind: "statuses",
              rows: [
                { status: "draft", text: "Created by evaluation; awaiting a decision." },
                { status: "approved", text: "Approved by a human; ready to dispatch." },
                { status: "rejected", text: "Declined. Final." },
                { status: "dispatched", text: "Sent on. Final." },
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Rules the system enforces",
          blocks: [
            {
              kind: "list",
              items: [
                "Drafts never auto-approve, and nothing dispatches without approval.",
                "Decisions use the request version: if someone else decided first, you get `STALE_VERSION` and the list reloads.",
                "Dispatch requires `inventory_manager` or the `replenishment.manage` permission at the request's site.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Messages and how to fix them",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "Working location required", meaning: "No bin selected for the policy.", fix: "Select a barn or bin in the header." },
                { code: "STALE_VERSION", meaning: "Someone else decided this request.", fix: "Review the reloaded list and act again if needed." },
                { code: "DISPATCH_NOT_APPROVED", meaning: "Only approved requests can be dispatched.", fix: "Have an approver approve it first." },
                { code: "REPLENISHMENT_STATE_CONFLICT", meaning: "The request is no longer in a state that allows this action.", fix: "Reload." },
                { code: "INVALID_STOCK_POLICY_INPUT", meaning: "A policy value is invalid (for example negative).", fix: "Enter zero or positive numbers." },
                { code: "MODULE_DISABLED", meaning: "Replenishment is switched off.", fix: "Ask an organization administrator to enable it." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            { kind: "subheading", text: "How do I pick demand and safety stock?" },
            { kind: "p", text: "Use the Dashboard's consumed quantities for recent periods to estimate daily demand, and set safety stock to cover delivery delays." },
          ],
        },
      ],
      related: ["procurement", "dashboard", "consume"],
      terms: ["stock-policy", "reorder-point", "average-daily-demand", "lead-time", "safety-stock", "replenishment-request", "dispatch", "optimistic-version"],
    },

    compliance: {
      title: "Compliance",
      summary:
        "Manage Veterinary Feed Directives (VFDs): create animal groups, issue and revoke VFDs, load historical evidence, and compute withdrawal clearance before animals ship.",
      audience: "Veterinarians and inventory managers.",
      sections: [
        {
          id: "overview",
          title: "What Compliance covers",
          blocks: [
            {
              kind: "p",
              text: "A VFD is the legal authorization that links a veterinarian, a medical item, an animal group, a validity window, and a dose limit. Consume checks the VFD before writing anything. Compliance also answers two audit questions: was this use authorized, and when may these animals ship?",
            },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "You need `veterinarian` or a custom role with `compliance.read` / `compliance.write` at the site (organization administrators always have it), and the module must be enabled. `inventory_manager` alone does not open Compliance — grant a compliance permission or the veterinarian role.",
                "The medical item must exist in the Catalog as a `Medical product`. Tick `Requires VFD` there for products that need one.",
                "Each site's timezone (set in Locations) is used as the farm clock for withdrawal.",
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "Animal groups and VFDs are listed for the first site in your location list.",
            },
          ],
        },
        {
          id: "animal-groups",
          title: "Create an animal group",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Site", required: true, text: "Farm where the group is managed." },
                { name: "Code", required: false, text: "Group code. Empty = 8-hex code." },
                { name: "Name", required: true, text: "Herd or batch name." },
              ],
            },
            { kind: "p", text: "Click `Create`. Dose limits are tracked per animal group." },
          ],
        },
        {
          id: "issue-vfd",
          title: "Issue a VFD",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Authorization code", required: true, text: "Official authorization code from the veterinarian." },
                { name: "Medical item", required: true, text: "Only medical products are listed." },
                { name: "Animal group", required: true, text: "Group the VFD covers." },
                { name: "Dose limit", required: true, text: "Maximum total dose allowed, in the dose unit." },
                { name: "Dose UoM", required: true, text: "Unit of the limit (e.g. mg, mL, dose). Consumption must use this unit." },
                { name: "Valid from (optional)", required: false, text: "Start of validity, in your browser's local time. Blank = the server's current time (UTC now)." },
                { name: "Valid to", required: true, text: "End of validity, local time." },
              ],
            },
            { kind: "p", text: "Click `Issue VFD`. You see `VFD issued (immutable version row).`" },
          ],
        },
        {
          id: "vfd-list",
          title: "VFD list and revocation",
          blocks: [
            {
              kind: "list",
              items: [
                "Each VFD shows `authorization code v<version>`, plus `revoked` once revoked.",
                "`Revoke` ends the authorization from now on. The original validity window is kept unchanged as history (`VFD revoked (validity window unchanged).`).",
                "To change a VFD, issue a new version with the same authorization code. Existing versions are never edited.",
              ],
            },
          ],
        },
        {
          id: "evidence",
          title: "Load VFD evidence",
          blocks: [
            {
              kind: "steps",
              items: [
                "Paste the VFD id (UUID) into `VFD id`.",
                "Click `Load`. The panel shows the stored authorization and every consumption recorded under it, rebuilt from stored facts.",
              ],
            },
          ],
        },
        {
          id: "withdrawal",
          title: "Compute withdrawal clearance",
          blocks: [
            {
              kind: "steps",
              items: [
                "Choose the `Animal group` and the `Item`.",
                "Click `Compute`. The result is calculated live from consumption records and the product's withdrawal days, in the site's timezone.",
              ],
            },
            {
              kind: "note",
              tone: "warn",
              text: "The clear date is the latest treatment date plus the withdrawal period, across all applicable treatments. There is no stored \"safe to ship\" flag — always compute it before shipping.",
            },
          ],
        },
        {
          id: "expiry-exposure",
          title: "Expiry exposure",
          blocks: [
            {
              kind: "p",
              text: "With Compliance on, Insights shows the value of stock expiring within your organization's windows and the value already expired. Windows, the daily scan horizon, and dated feed inclusion are set in `Admin console → Compliance → Expiry exposure`. Lots without an expiry date stay on the list. See `insights#expiry`.",
            },
          ],
        },
        {
          id: "rules",
          title: "Rules the system enforces",
          blocks: [
            {
              kind: "list",
              items: [
                "VFD-controlled consumption requires an explicitly selected VFD valid at the time of use. VFDs are never auto-picked, even when they overlap.",
                "Dose limits are checked before saving and protected against simultaneous use. Reaching the limit exactly is allowed; exceeding it is rejected.",
                "VFD versions are immutable; revocation is recorded once and never rewrites the validity window.",
                "Background jobs raise alerts for VFDs expiring soon and when consumption approaches a dose limit (80% by default).",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Messages and how to fix them",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "VFD_NOT_FOUND / VFD_EVIDENCE_NOT_FOUND", meaning: "No VFD with that id.", fix: "Check the UUID you pasted." },
                { code: "VFD_ALREADY_REVOKED", meaning: "The VFD was already revoked.", fix: "Reload the list." },
                { code: "ANIMAL_GROUP_NOT_FOUND", meaning: "The group no longer exists.", fix: "Reload and select again." },
                { code: "DUPLICATE_ANIMAL_GROUP_CODE", meaning: "A group with that code exists.", fix: "Use another code." },
                { code: "MODULE_DISABLED", meaning: "Compliance is switched off.", fix: "Ask an organization administrator to enable it." },
                { code: "FORBIDDEN", meaning: "No compliance permission at that site.", fix: "Ask for the `veterinarian` role, or another role with `compliance.manage`, at the site. `inventory_manager` alone is not enough." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            { kind: "subheading", text: "Two VFDs overlap for the same group and product. Which is used?" },
            { kind: "p", text: "Whichever the person consuming selects. Dose counts against the selected VFD only." },
          ],
        },
      ],
      related: ["consume", "catalog", "locations", "ledger"],
      terms: ["vfd", "vfd-version", "vfd-revocation", "animal-group", "dose-limit", "withdrawal-period", "withdrawal-clearance", "vfd-evidence", "medical-product"],
    },

    "feed-storage": {
      title: "Feed storage",
      summary:
        "Track feed weight across sack warehouses and hoppers per site or barn, receive supplier feed invoices, log mode-validated consumption, and review control signals.",
      audience: "Inventory managers, barn operators, approvers, and directors.",
      sections: [
        {
          id: "overview",
          title: "What Feed storage is for",
          blocks: [
            {
              kind: "p",
              text: "Every feed movement writes canonical mass weight to the ledger while keeping the entered unit (sacks, kg, ton, lb, L, or m3). This screen aggregates live totals independent of container kind and drives tabs from the effective storage mode (Sacks, Hoppers, or Both).",
            },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "Set site/barn storage modes and bin kinds (sack storage or hopper with fixed capacity unit) in Locations.",
                "Configure sack weight on supplier feed items and bulk density (kg/L) on reference products for volume hoppers in Catalog.",
              ],
            },
          ],
        },
        {
          id: "storage",
          title: "Storage & sack-to-hopper transfers",
          blocks: [
            {
              kind: "p",
              text: "Sack bins derive whole sacks plus open-sack remainder weight. Hoppers display fill percentage in their fixed capacity unit. In Both-mode sites/barns, partial sack-to-hopper transfers create a traceable child lot in the hopper.",
            },
          ],
        },
        {
          id: "receipts",
          title: "Feed receipts",
          blocks: [
            {
              kind: "p",
              text: "Upload feed PDF invoices scoped to feed intake, or receive confirmed feed PO lines directly into bins allowed by the site/barn mode.",
            },
          ],
        },
        {
          id: "consume",
          title: "Consumption",
          blocks: [
            {
              kind: "p",
              text: "Sack bins accept sacks or mass units; hoppers accept consumption only in their fixed capacity unit. A live preview converts entered quantities into base weight before posting.",
            },
          ],
        },
        {
          id: "control",
          title: "Control signals",
          blocks: [
            {
              kind: "p",
              text: "Review consumption-to-purchase ratios, cover days, over-receipts (in weight and sacks), and physical count / hopper dip-reading variances.",
            },
          ],
        },
        {
          id: "rules",
          title: "Fail-closed rules",
          blocks: [
            {
              kind: "list",
              items: [
                "Volume hoppers fail closed when any stored item lacks bulk density (fill shows unavailable instead of zero).",
                "Sack entries fail closed if item sack weight is not configured.",
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            {
              kind: "p",
              text: "How are open sacks tracked? Open sacks are derived dynamically as weight remainder below one full sack — no separate open-sack table is needed.",
            },
          ],
        },
      ],
      related: ["locations", "catalog", "procurement", "consume", "transfers"],
      terms: ["item-class", "inventory-item", "lot"],
    },

    "feed-mill": {
      title: "Feed mill",
      summary:
        "Record ration recipes as immutable versions and log the mill batches produced from them. Mill production is kept separate from barn stock.",
      audience: "Inventory managers and users with `feed_mill.manage`.",
      sections: [
        {
          id: "overview",
          title: "What Feed mill is for",
          blocks: [
            {
              kind: "p",
              text: "A ration is a recipe version: name, version number, target stage, and ingredient inclusion percentages totalling 100. A mill batch records what the mill produced from a ration version. A batch is not barn inventory — it holds no bin balance until goods are received or transferred into a bin.",
            },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "You need `inventory_manager` or `feed_mill.manage`, and the module must be enabled.",
                "Ingredients must exist in the Catalog with class `Feed ingredient`; only those are listed.",
              ],
            },
          ],
        },
        {
          id: "rations",
          title: "Create a ration version",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Name", required: true, text: "Ration name." },
                { name: "Version", required: false, text: "1 or more (default 1). Increase it when the formula changes." },
                { name: "Target stage", required: true, text: "Stage the ration targets, e.g. nursery or finisher." },
                { name: "Feed ingredient", required: true, text: "Ingredient on the line." },
                { name: "% inclusion", required: true, text: "Percent of this ingredient. Lines must total exactly 100 (default 100)." },
              ],
            },
            { kind: "p", text: "Click `Create ration`. You see `Ration version created. Inclusion lines must total 100.`" },
            { kind: "note", tone: "note", text: "This form creates a ration version with one ingredient line, so its inclusion must be 100." },
          ],
        },
        {
          id: "batches",
          title: "Record a mill batch",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Ration", required: true, text: "Ration version used, shown as `name v<version>`." },
                { name: "Mill lot code", required: false, text: "Mill lot identity, unique in the organization. Empty = 8-hex code." },
                { name: "Quantity", required: true, text: "Amount produced." },
                { name: "UoM", required: true, text: "Unit of the quantity." },
                { name: "Produced at (optional)", required: false, text: "Blank = now (UTC)." },
              ],
            },
            { kind: "p", text: "Click `Record batch`. You see `Mill batch recorded. This is not barn inventory until received/transferred.`" },
          ],
        },
        {
          id: "lists",
          title: "Rations and batches lists",
          blocks: [
            {
              kind: "list",
              items: [
                "`Rations` shows `name v<version> · stage` with each ingredient and its percentage.",
                "`Batches` shows `mill lot code · quantity unit`.",
              ],
            },
          ],
        },
        {
          id: "rules",
          title: "Rules the system enforces",
          blocks: [
            {
              kind: "list",
              items: [
                "Ration versions and their lines cannot be edited; a recipe change is a new version.",
                "Name + version is unique.",
                "Inclusion percentages must total 100.",
                "Batches cannot be edited after recording.",
              ],
            },
          ],
        },
        {
          id: "errors",
          title: "Messages and how to fix them",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "INCLUSION_TOTAL_MISMATCH", meaning: "Lines do not total 100%.", fix: "Set `% inclusion` to 100 for a single-ingredient version." },
                { code: "DUPLICATE_RATION_VERSION", meaning: "That name and version already exist.", fix: "Increase the version number." },
                { code: "DUPLICATE_FEED_BATCH_LOT_CODE", meaning: "That mill lot code exists.", fix: "Use another code or leave it blank." },
                { code: "RATION_NOT_FOUND", meaning: "The ration no longer exists.", fix: "Reload and select again." },
                { code: "MODULE_DISABLED", meaning: "Feed mill is switched off.", fix: "Ask an organization administrator to enable it." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            { kind: "subheading", text: "Why doesn't a batch show in working stock?" },
            { kind: "p", text: "Mill production is not barn inventory. Stock appears in a bin only after a receipt or transfer." },
          ],
        },
      ],
      related: ["catalog", "procurement", "transfers"],
      terms: ["ration", "ration-line", "feed-batch", "mill-lot-code", "inventory-item"],
    },

    admin: {
      title: "Admin console",
      summary:
        "Organization administration: your access overview, organization settings and module switches, the balance window, users, access requests, role grants, custom roles, units of measure, and supplier identification types.",
      audience: "Organization administrators. Inventory managers can also open Role grants.",
      sections: [
        {
          id: "overview",
          title: "What the Admin console contains",
          blocks: [
            {
              kind: "list",
              items: [
                "`/admin` — access overview, management links, preferences, and module tiles (including balance window and count policy).",
                "`/admin/insights` — Insights defaults, overrides, thresholds, KPI cards, landing pages, scope, and change history.",
                "`/admin/users` — invite and update users.",
                "`/admin/access-requests` — approve or reject people who asked to join.",
                "`/admin/grants` — assign roles at sites and create custom roles.",
                "`/admin/uom` — unit types and units of measure.",
                "`/admin/identifier-types` — kinds of supplier identification number.",
              ],
            },
            { kind: "p", text: "Sub-pages have a round back button in the header that returns to the console." },
          ],
        },
        {
          id: "before",
          title: "Before you start",
          blocks: [
            {
              kind: "list",
              items: [
                "The console, Users, Access requests, and Units of measure require `tenant_admin` (shown as Organization admin). Others see `Admin access required`.",
                "Insights configuration (`/admin/insights`) opens for holders of `insights.configure` or `insights.scope.assign` (organization admins hold both).",
                "Role grants also opens for inventory managers (open `/admin/grants` directly). They assign site roles by pasting the user's UUID; the user directory and custom roles are for organization administrators only.",
              ],
            },
          ],
        },
        {
          id: "console",
          access: MODULE_ACCESS.adminConsole,
          title: "Management and preferences",
          blocks: [
            {
              kind: "list",
              items: [
                "`Management & preferences` tiles: `User management`, `Manage UoM catalog`, default language, and session idle timeout. The balance window is on the Balance report.",
                "`User management` opens users, access requests, role grants, and API access tokens. When access requests are waiting, that tile (and the `User management` tile on the console) shows a count (up to `99+`). The same count appears on `Admin console` in the sidebar.",
                "Your own role grants live under `My account → Your access`, not on this console.",
              ],
            },
          ],
        },
        {
          id: "user-management",
          access: MODULE_ACCESS.adminConsole,
          title: "User management",
          blocks: [
            {
              kind: "list",
              items: [
                "`Manage users` creates and updates people in this organization.",
                "`Access requests` approves or rejects join requests with a site role.",
                "`Manage role grants` assigns site roles or organization admin.",
                "`API access tokens` lists every personal token in the organization so you can revoke one. People create their own tokens from `My account` when a role includes that permission.",
              ],
            },
          ],
        },
        {
          id: "api-tokens",
          access: MODULE_ACCESS.adminConsole,
          title: "API access tokens",
          blocks: [
            {
              kind: "p",
              text: "Open `Admin console → User management → API access tokens`. The table lists every personal token in the organization: owner, name, prefix, created, expires, last used, and status. `Revoke` refuses the next request that presents that token. You cannot create a token for someone else from here.",
            },
          ],
        },
        {
          id: "settings",
          access: MODULE_ACCESS.adminConsole,
          title: "Preferences and workbench modules",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Default language", required: true, text: "Language for users who have not chosen one. Anyone can still switch from the sidebar. This control is under `Management & preferences`." },
                { name: "Session idle timeout (minutes)", required: true, text: "Sign-out after this many minutes without API activity (5–240, default 15). Absolute JWT life still applies. Needs Redis (`REDIS_URL`) on the API for enforcement; changing the value applies on the next sign-in." },
                { name: "Allow access requests", required: false, text: "Open from the `Modules` tile. On: after Cognito sign-in (password, Google, or GitHub), someone can ask to join by exact organization code on `Choose an organization` — including first-time users with no membership. You decide in Access requests. Off: the requester still gets the same generic reply, and the page never confirms whether a code exists. This flag does not open Cognito to strangers; Cognito invite/federation policy still gates who can authenticate." },
                { name: "Pen / bin hierarchy", required: false, text: "Off by default. Off: creating a barn creates default storage and screens show site → barn. On: manage pens and bins manually." },
                { name: "Consume by FEFO", required: false, text: "On by default. On: lots are picked automatically (earliest expiry, then oldest receipt; lots with no expiry last). Off: every consume line must pick its lot." },
                { name: "Procurement", required: false, text: "Requests, purchase orders, and receiving at the site each have their own switch under the Procurement tile. Off hides that part and rejects its API calls. Procurement stays in the nav while at least one part is on. Historical requests and orders are kept." },
                { name: "Consume / Transfers / Ledger corrections / Replenishment / Compliance / Feed mill", required: false, text: "On by default. Off hides the module from every user and rejects its API calls. Historical data is kept. Consume by FEFO stays a separate control and only changes how lots are picked." },
                { name: "Balance window", required: false, text: "Alert period, moving window, band rule, and width. Set them in the Balance report header. `Save my dashboard` keeps that setup for the signed-in user on this browser. The table alerts keep the organization's window." },
                { name: "Inventory counts", required: false, text: "Variance tolerance, distinct-approver threshold, and stale-days policy for count APIs. Open from its `Modules` tile." },
              ],
            },
            { kind: "p", text: "Click a module tile to open its configuration. Toggle changes save immediately (`Settings saved.`). Count policy uses its Save button. Each person saves their own dashboard from the Balance report." },
            { kind: "note", tone: "warn", text: "Switching a module off also hides its guide in this manual." },
          ],
        },
        {
          id: "insights",
          access: MODULE_ACCESS.adminConsole,
          title: "Insights settings",
          blocks: [
            {
              kind: "p",
              text: "Open `Admin console → Insights configuration` (or `Configure Insights` from Insights). Needs `insights.configure`.",
            },
            {
              kind: "fields",
              rows: [
                { name: "Insights / Show money", required: false, text: "Organization switches for the Insights area and money columns." },
                { name: "Default range / bucket / longest range", required: false, text: "Default date range in days, bucket, and the longest range a read may cover." },
                { name: "Smallest cost base for waste rate", required: false, text: "Hide the waste rate when the cost base is below this amount." },
              ],
            },
            { kind: "note", tone: "note", text: "Each save shows what will change. Concurrent edits return `STALE_VERSION` — reload and try again." },
          ],
        },
        {
          id: "expiry",
          access: MODULE_ACCESS.adminConsole,
          title: "Expiry exposure",
          blocks: [
            {
              kind: "p",
              text: "Open `Admin console → Compliance → Expiry exposure` while Compliance is on. Needs `insights.configure`.",
            },
            {
              kind: "fields",
              rows: [
                { name: "expiry_buckets_days", required: false, text: "1–5 ascending day boundaries, 1–730. Default `30, 60, 90`. Override per product category or product, for example vaccines at `15, 30, 60`." },
                { name: "expiry_scan_within_days", required: false, text: "How far ahead the daily scan looks, 1–730. Leave it unset and the scan uses the largest bucket." },
                { name: "expiry_include_feed", required: false, text: "Off by default. On: dated feed lots join the windows and the scan. Lots with no expiry date are listed either way." },
              ],
            },
            {
              kind: "note",
              tone: "note",
              text: "With Compliance off, this section is hidden, `Expiry` is hidden, and the daily scan stays at 30 days.",
            },
          ],
        },
        {
          id: "insights-scope",
          access: MODULE_ACCESS.adminConsole,
          title: "Insights scope",
          blocks: [
            {
              kind: "steps",
              items: [
                "Open Insights configuration → Insights scope and choose a person.",
                "Choose a mode: From site roles, Whole organization (administrators only), or Restricted.",
                "For Restricted, add rules by kind and value, review the preview, then Save.",
              ],
            },
            {
              kind: "note",
              tone: "warn",
              text: "You cannot grant a wider scope than your own. Refusals return `INSIGHTS_SCOPE_FORBIDDEN`.",
            },
          ],
        },
        {
          id: "balance-window",
          access: MODULE_ACCESS.insights,
          title: "Balance window",
          blocks: [
            {
              kind: "p",
              text: "Organization defaults and overrides live under `Admin → Insights configuration → Balance window`. Your personal chart window still saves from the Balance report header (`Save my dashboard`).",
            },
            {
              kind: "fields",
              rows: [
                { name: "Period", required: true, text: "`Weekly (ISO weeks)` or `Monthly` (organization default)." },
                { name: "Moving window (periods)", required: true, text: "How many completed periods feed the average, 1–24." },
                { name: "Band rule / width", required: true, text: "`± percent` or `± standard deviations`, and the width." },
                { name: "Alerting measures", required: false, text: "ordered, received, consumed — turn one off to stop its alerts without hiding the figure." },
                { name: "Overrides", required: false, text: "Add a site, category, or product override. Alerts show `set for …` provenance. Revoking returns the next level up." },
              ],
            },
          ],
        },
        {
          id: "thresholds",
          access: MODULE_ACCESS.adminConsole,
          title: "Thresholds",
          blocks: [
            {
              kind: "p",
              text: "Cover, waste, price, and supplier thresholds under Insights configuration. Cover, waste target, price tolerance, and lead-time tolerance can be overridden per site, category, or product.",
            },
            {
              kind: "note",
              tone: "tip",
              text: "People without configuration rights can try cover values with Scenario on Insights → Stock. Scenarios are never saved for others until Save as default (configure only).",
            },
          ],
        },
        {
          id: "kpi-catalog",
          access: MODULE_ACCESS.adminConsole,
          title: "Cards on Insights and the Panel",
          blocks: [
            {
              kind: "steps",
              items: [
                "Open Insights configuration → Cards.",
                "Enter 3 to 6 card codes for Insights and for the Panel, in order (comma-separated).",
                "Save. Turning a card off hides it; it does not delete history.",
              ],
            },
          ],
        },
        {
          id: "landing",
          access: MODULE_ACCESS.adminConsole,
          title: "Landing page by role",
          blocks: [
            {
              kind: "p",
              text: 'JSON map of role to `/` or `/insights`. Example: `{"director":"/insights"}`. If that page is off or the person has no access, they land on the Panel.',
            },
          ],
        },
        {
          id: "audit",
          access: MODULE_ACCESS.adminConsole,
          title: "Change history",
          blocks: [
            {
              kind: "list",
              items: [
                "Every settings, override, and scope change is listed with person, time, and before/after values.",
                "Saving with outdated values shows `STALE_VERSION`. Reload and apply your change again.",
              ],
            },
          ],
        },
        {
          id: "users",
          access: MODULE_ACCESS.adminConsole,
          title: "Users",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Email", required: true, text: "Unique in the organization, not case-sensitive. It must match their Cognito, Google, or GitHub email." },
                { name: "Admin label", required: true, text: "How you recognize them in the directory (1–255 characters). It is not the profile name they see. On `Update user` the current label is already filled in." },
                { name: "Password", required: false, text: "Leave blank when sign-in is through Cognito (password invite, Google, or GitHub). If you set one, it must be at least 8 characters. Used for LAN and development hosts." },
                { name: "New password (optional)", required: false, text: "On `Update user`: leave empty to keep the current password." },
              ],
            },
            { kind: "p", text: "`Invite user` adds the account. Their profile name is filled from Cognito on first sign-in; until then the directory shows `Profile name pending (set from Cognito on first login).` A new user has no access until you assign a role in Role grants, or approve an access request." },
            {
              kind: "list",
              items: [
                "Each directory row has icon actions: pencil (`Edit`), clock (`Activity`), and an Active/Inactive switch (`Deactivate`).",
                "The pencil opens the admin label / optional password form on that row (there is no separate update panel below the list).",
                "Turning the Active switch off retires membership without hard-delete: the person loses access to this organization; history and grants stay on record. You cannot deactivate yourself or the last organization administrator. There is no in-app reactivate — the switch stays off once inactive.",
                "The clock opens a timeline composed from membership, role grants, linked identities, and actions that user performed (ledger, transfers, counts, and similar). There is no separate activity table. Filter by Access / Operations / Compliance or a From–To date range; empty results under a filter mean nothing matched, not that the user is missing.",
              ],
            },
          ],
        },
        {
          id: "access-requests",
          access: MODULE_ACCESS.adminConsole,
          title: "Access requests",
          blocks: [
            {
              kind: "p",
              text: "People who have already signed in can ask to join from `Choose an organization`. Pending requests are listed at `/admin/access-requests`. Only an organization administrator can open it.",
            },
            {
              kind: "p",
              text: "Each row shows the requester's email, how they signed in, a shortened identity, and their message if they wrote one. Select a row to decide it. An empty list says `No pending access requests.`",
            },
            {
              kind: "fields",
              rows: [
                { name: "Admin label", required: false, text: "Directory label for this person. Not their profile name." },
                { name: "Role for the requester", required: true, text: "Site role granted on approval: `Inventory manager`, `Approver`, `Veterinarian`, `Purchase requests`, `Purchase orders`, or `Receive at site`. Organization admin (`tenant_admin`) cannot be granted here." },
                { name: "Site for the role", required: true, text: "Farm where that role applies. The list starts on the first site." },
                { name: "Note (optional)", required: false, text: "Audit note for the decision, up to 500 characters." },
              ],
            },
            {
              kind: "list",
              items: [
                "`Approve` grants that one role at that site and shows `Access request approved.`",
                "`Reject` grants nothing and shows `Access request rejected.`",
              ],
            },
            {
              kind: "note",
              tone: "warn",
              text: "To make someone an organization administrator, approve a site role here and then assign `tenant_admin` in Role grants.",
            },
          ],
        },
        {
          id: "grants",
          access: MODULE_ACCESS.adminGrants,
          title: "Role grants",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "User id", required: true, text: "Administrators pick from the directory (`admin label — email`); inventory managers paste the user's UUID." },
                { name: "Role code", required: true, text: "A built-in role (inventory_manager, approver, veterinarian, procurement_requests, procurement_orders, procurement_receive), a custom role, or tenant_admin." },
                { name: "Site", required: true, text: "Farm where the role applies. tenant_admin is organization-wide but still recorded with a site." },
              ],
            },
            { kind: "p", text: "Click `Assign grant`. Grants are checked live; the user sees new modules after reloading the page." },
            { kind: "p", text: "`Your roles` at the top lists your own grants." },
          ],
        },
        {
          id: "custom-roles",
          access: MODULE_ACCESS.adminConsole,
          title: "Custom roles",
          blocks: [
            {
              kind: "fields",
              rows: [
                { name: "Role code", required: true, text: "Lowercase letters, digits, and underscores, starting with a letter, e.g. `barn_lead`." },
                { name: "Role name", required: true, text: "Readable name." },
                { name: "Permissions", required: false, text: "Tick each capability the role bundles (Locations, Catalog, Consume stock, Purchase requests, and so on)." },
              ],
            },
            { kind: "p", text: "Click `Create role`, then assign it at a site like any other role." },
          ],
        },
        {
          id: "uom",
          access: MODULE_ACCESS.adminConsole,
          title: "Units of measure",
          blocks: [
            {
              kind: "list",
              items: [
                "`Seed standard types/units` adds a standard set of unit types and units in one click — a good first step.",
                "`Create unit type`: type code (e.g. `dose`) and name.",
                "`Create unit`: type, unit code (e.g. `doses`), and name.",
                "`Deactivate` / `Activate` per type or unit. Inactive units cannot be used for new work.",
              ],
            },
            { kind: "note", tone: "warn", text: "Quantities must use the same unit type as the item's base unit — a dose item is never consumed in kg or L." },
          ],
        },
        {
          id: "errors",
          title: "Messages and how to fix them",
          blocks: [
            {
              kind: "errors",
              rows: [
                { code: "Admin access required", meaning: "You lack `tenant_admin`.", fix: "Ask an existing organization administrator." },
                { code: "DUPLICATE_USER_EMAIL", meaning: "Email already registered in the organization.", fix: "Use a different email or update the existing user." },
                { code: "USER_NOT_FOUND", meaning: "No user with that id.", fix: "Check the UUID or pick from the directory." },
                { code: "DUPLICATE_UOM_CODE", meaning: "The unit or type code exists.", fix: "Use another code, or reactivate the existing one." },
                { code: "UOM_TYPE_NOT_FOUND", meaning: "The selected type no longer exists.", fix: "Reload and pick again." },
                { code: "VALIDATION_ERROR", meaning: "A field is invalid (e.g. password shorter than 8).", fix: "Correct the field and retry." },
                { code: "FORBIDDEN", meaning: "You cannot assign grants at that site.", fix: "You need `inventory_manager` there, or `tenant_admin`." },
              ],
            },
          ],
        },
        {
          id: "faq",
          title: "Frequently asked questions",
          blocks: [
            { kind: "subheading", text: "I assigned a role but the user still doesn't see the module." },
            { kind: "p", text: "Ask them to reload. Also check the module is switched on and the grant is at the right site." },
          ],
        },
      ],
      related: ["getting-started", "locations", "catalog", "dashboard"],
      terms: ["tenant-admin", "access-request", "role", "role-grant", "custom-role", "permission", "module-flag", "uom", "uom-type", "balance-window", "pen-bin-hierarchy", "fefo"],
    },
  },

  glossary: {
    tenant: { term: "Organization", definition: "Your private space in VetPharma Track. All data, users, and settings belong to one organization and are invisible to others. The role code for its administrator is still `tenant_admin`.", modules: ["getting-started", "admin"] },
    "tenant-slug": { term: "Organization code", definition: "Short identifier of an organization. After sign-in you pick one from `Choose an organization`. To ask to join another, type this code exactly — the page does not search or confirm it.", example: "`agro-north`", modules: ["getting-started", "admin"] },
    "access-request": { term: "Access request", definition: "A request to join an organization, sent from `Choose an organization` with an exact organization code. An organization administrator approves it with one site role, or rejects it. Organization admin cannot be granted from that screen.", modules: ["getting-started", "admin"] },
    site: { term: "Site", definition: "A farm. The top of the location tree and the boundary for role grants. Has a country and timezone.", modules: ["locations", "admin", "procurement"] },
    barn: { term: "Barn", definition: "A building within a site. In simple mode it holds stock through its default storage.", modules: ["locations"] },
    pen: { term: "Pen", definition: "An animal-group area inside a barn. Used only when the pen/bin hierarchy is on.", modules: ["locations"] },
    bin: { term: "Bin", definition: "A storage point where stock is tracked. Can hold several products at once.", modules: ["locations", "consume", "transfers"] },
    "default-storage": { term: "Default storage", definition: "The bin created automatically under a barn in simple mode, so the barn can hold stock without pens and bins.", modules: ["locations"] },
    "working-location": { term: "Working location", definition: "The site, barn, and optionally pen and bin selected in the header. Screens use it as the place you are working.", modules: ["getting-started", "dashboard", "consume", "procurement", "replenishment"] },
    "pen-bin-hierarchy": { term: "Pen / bin hierarchy", definition: "Organization setting that enables manual pens and bins. Off by default.", modules: ["locations", "admin"] },
    role: { term: "Role", definition: "A named bundle of permissions, such as `inventory_manager` or `approver`.", modules: ["getting-started", "admin"] },
    "role-grant": { term: "Role grant", definition: "Assignment of one role to one user at one site. Access is always checked against live grants.", modules: ["getting-started", "admin"] },
    permission: { term: "Permission", definition: "A single capability, such as `stock.consume`. Roles bundle permissions.", modules: ["getting-started", "admin"] },
    "custom-role": { term: "Custom role", definition: "An organization-defined role with a hand-picked set of permissions.", modules: ["admin"] },
    "tenant-admin": { term: "Organization admin", definition: "Role with full access to the Admin console and every enabled module across the organization.", modules: ["admin", "getting-started"] },
    "inventory-manager": { term: "Inventory manager", definition: "Site role for daily inventory work: locations, catalog, consume, procurement, transfers, corrections, replenishment, feed mill, and grants at that site.", modules: ["getting-started"] },
    approver: { term: "Approver", definition: "Site role that decides purchase requests and replenishment requests.", modules: ["procurement", "replenishment"] },
    veterinarian: { term: "Veterinarian", definition: "Site role that manages VFDs, animal groups, evidence, and withdrawal clearance.", modules: ["compliance"] },
    "procurement-roles": { term: "Isolated procurement roles", definition: "`procurement_requests`, `procurement_orders`, and `procurement_receive`: each unlocks exactly one Procurement tab.", modules: ["procurement", "admin"] },
    "reference-product": { term: "Reference product", definition: "Canonical product identity (class, base unit, stage, medical facts). Supplier items link to it.", modules: ["catalog"] },
    "inventory-item": { term: "Supplier item (inventory item)", definition: "The stockable, orderable SKU used in orders, receipts, consumption, and stock — including pack presentation.", modules: ["catalog", "procurement", "consume"] },
    "item-class": { term: "Item class", definition: "`supply`, `feed_ingredient`, `supervised_supply`, or `medical_product`. Fixed after creation. Supervised supply carries an active ingredient and may require VFD without full medical attributes.", modules: ["catalog"] },
    supplier: { term: "Supplier", definition: "External vendor who sells inventory items to your organization.", modules: ["suppliers", "catalog", "procurement", "receipt-intake"] },
    "supplier-sku": { term: "Supplier SKU", definition: "The vendor's own product code, as printed on their invoice.", modules: ["catalog"] },
    uom: { term: "Unit of measure (UoM)", definition: "Unit for quantities, from the organization's UoM catalog.", example: "`kg`, `L`, `doses`", modules: ["admin", "catalog", "consume"] },
    "uom-type": { term: "Unit type", definition: "Family of units, such as mass, volume, or dose. Quantities must stay within the base unit's type.", modules: ["admin", "catalog"] },
    "base-uom": { term: "Base UoM", definition: "An item's stockkeeping unit. Every ledger quantity for the item uses it.", modules: ["catalog"] },
    presentation: { term: "Presentation", definition: "Pack size as on the label for a supplier item (SKU).", example: "`100 ML`", modules: ["catalog"] },
    "stage-applicability": { term: "Stage applicability", definition: "Production stage a product applies to: ambos (both), ceba, or cria.", modules: ["catalog"] },
    characteristics: { term: "Characteristics", definition: "Optional free-text description of a reference product (composition, form, traits).", modules: ["catalog"] },
    "how-to-apply": { term: "How to apply", definition: "Optional usage or application instructions on a reference product.", modules: ["catalog"] },
    warnings: { term: "Warnings", definition: "Optional safety or handling cautions on a reference product.", modules: ["catalog"] },
    "active-ingredient": { term: "Active ingredient", definition: "The principle active of a medical product or supervised supply.", modules: ["catalog"] },
    "medical-product": { term: "Medical product", definition: "Item class for medicines and vaccines; carries VFD, withdrawal, and storage facts, and requires lot expiry at receipt.", modules: ["catalog", "compliance"] },
    "storage-condition": { term: "Storage condition", definition: "Ambient, refrigerated, or frozen.", modules: ["catalog"] },
    "controlled-schedule": { term: "Controlled schedule", definition: "Optional label for controlled substances.", modules: ["catalog"] },
    "soft-deactivate": { term: "Deactivate (soft)", definition: "Retiring a record without deleting it. It leaves pickers but keeps its history.", modules: ["locations", "catalog", "admin"] },
    ledger: { term: "Ledger", definition: "The append-only record of every stock movement. All balances are calculated from it.", modules: ["getting-started", "ledger"] },
    "ledger-transaction": { term: "Ledger transaction", definition: "One signed movement row: positive for stock in, negative for stock out.", modules: ["ledger", "consume"] },
    "movement-type": { term: "Movement type", definition: "`receipt`, `consumption`, `waste`, `transfer_in`, `transfer_out`, or `adjustment`.", modules: ["ledger"] },
    "stock-on-hand": { term: "Stock on hand", definition: "Sum of ledger quantities for an item at a location, optionally as of a moment.", modules: ["dashboard"] },
    "bin-contents": { term: "Bin contents", definition: "Every product with positive on-hand in a bin.", modules: ["dashboard"] },
    lot: { term: "Lot", definition: "A traceable physical batch created at receipt, linked to its PO line. It has no stored balance.", modules: ["procurement", "consume", "transfers"] },
    "lot-code": { term: "Lot code", definition: "Identifier of a lot, usually the supplier's batch number.", modules: ["procurement"] },
    "expiry-date": { term: "Expiry date", definition: "Date a lot expires. Required for medical lots; drives FEFO and expiry alerts.", modules: ["procurement", "consume"] },
    fefo: { term: "FEFO", definition: "First-expiry, first-out: lots expiring soonest are used first; equal expiries use the oldest receipt first, and lots with no expiry go last.", modules: ["consume", "admin"] },
    consumption: { term: "Consumption", definition: "A negative ledger movement recording usage from a bin.", modules: ["consume"] },
    "purchase-request": { term: "Purchase request", definition: "A request for goods without supplier or price, decided by an approver.", modules: ["procurement"] },
    "purchase-order": { term: "Purchase order (PO)", definition: "An order to a supplier for a destination site. Its status is calculated from confirmation and receipts.", modules: ["procurement"] },
    "po-line": { term: "PO line", definition: "One priced line of a PO: item, quantity, unit, unit cost, currency.", modules: ["procurement"] },
    "po-receipt": { term: "PO receipt", definition: "One arrival against a PO line, partial or repeated. Records actual cost and creates a lot.", modules: ["procurement", "receipt-intake"] },
    "over-receipt": { term: "Over-receipt", definition: "Receiving more than ordered. Allowed and flagged as `OVER_RECEIVED`.", modules: ["procurement"] },
    "receipt-attachment": { term: "Receipt attachment", definition: "A supplier invoice or receipt file attached to a PO.", modules: ["procurement"] },
    "supplier-invoice-ref": { term: "Supplier invoice ref", definition: "Invoice number from the supplier's document.", example: "`FERI1889419`", modules: ["procurement", "receipt-intake"] },
    "receipt-import": { term: "Receipt import", definition: "A stored supplier PDF with its extraction and review state. Never changes stock.", modules: ["receipt-intake"] },
    transfer: { term: "Transfer", definition: "Moving an entire lot between bins: initiated, then completed or cancelled.", modules: ["transfers"] },
    "transfer-legs": { term: "Transfer legs", definition: "The pair of equal and opposite ledger movements (`transfer_out` and `transfer_in`) written when a transfer completes.", modules: ["transfers"] },
    correction: { term: "Correction", definition: "A linked `adjustment` that fully reverses an earlier movement.", modules: ["ledger"] },
    "stock-policy": { term: "Stock policy", definition: "Reorder inputs for an item at a bin: average daily demand, lead time, safety stock.", modules: ["replenishment"] },
    "reorder-point": { term: "Reorder point (ROP)", definition: "Calculated as demand × lead time days + safety stock. Never typed.", example: "5/day × 7 days + 10 = 45", modules: ["replenishment"] },
    "average-daily-demand": { term: "Average daily demand", definition: "Average units consumed per day at a bin.", modules: ["replenishment"] },
    "lead-time": { term: "Lead time", definition: "Days between ordering and arrival; fractions are allowed.", modules: ["replenishment"] },
    "safety-stock": { term: "Safety stock", definition: "Buffer quantity held to cover delays and demand spikes.", modules: ["replenishment"] },
    "replenishment-request": { term: "Replenishment request", definition: "System-generated draft raised when stock reaches the reorder point. Needs human approval.", modules: ["replenishment"] },
    dispatch: { term: "Dispatch", definition: "Final step for an approved replenishment request, done by an inventory manager.", modules: ["replenishment"] },
    "optimistic-version": { term: "Version (v1, v2…)", definition: "Counter on requests that prevents two people overwriting each other's decision. A stale decision returns `STALE_VERSION`.", modules: ["procurement", "replenishment"] },
    vfd: { term: "VFD (Veterinary Feed Directive)", definition: "Legal authorization linking a veterinarian, medical item, animal group, validity window, and dose limit. Always selected explicitly.", modules: ["compliance", "consume", "catalog"] },
    "vfd-version": { term: "VFD version", definition: "VFDs are immutable; an amendment is a new version under the same authorization code.", modules: ["compliance"] },
    "vfd-revocation": { term: "VFD revocation", definition: "Ending a VFD from now on. Recorded once; the validity window is not rewritten.", modules: ["compliance"] },
    "animal-group": { term: "Animal group", definition: "A site-scoped herd or batch a VFD applies to. Dose limits are tracked per group.", modules: ["compliance"] },
    "dose-limit": { term: "Dose limit", definition: "Maximum total dose under a VFD. Exactly reaching it is allowed.", modules: ["compliance", "consume"] },
    "withdrawal-period": { term: "Withdrawal period", definition: "Minimum days after the last dose before animals may ship (`Withdrawal days` on the product).", modules: ["catalog", "compliance"] },
    "withdrawal-clearance": { term: "Withdrawal clearance", definition: "Live calculation of the clear date: latest treatment plus withdrawal period, in the site's timezone.", modules: ["compliance"] },
    "vfd-evidence": { term: "VFD evidence", definition: "Historical reconstruction of a VFD and every consumption under it.", modules: ["compliance"] },
    ration: { term: "Ration", definition: "Immutable mill recipe version: name, version, target stage, ingredient lines.", modules: ["feed-mill"] },
    "ration-line": { term: "Ration line", definition: "An ingredient and its inclusion percentage in a ration. Lines total 100%.", modules: ["feed-mill"] },
    "feed-batch": { term: "Mill batch", definition: "Immutable record of what the mill produced from a ration version. Not barn inventory.", modules: ["feed-mill"] },
    "mill-lot-code": { term: "Mill lot code", definition: "Unique identifier of a mill batch.", modules: ["feed-mill"] },
    "balance-report": { term: "Balance report", definition: "Dashboard table and chart of ordered, received, and consumed quantities against their moving average.", modules: ["dashboard"] },
    "moving-average-band": { term: "Moving-average band", definition: "Allowed range around the average of earlier periods; outside it raises an alert.", modules: ["dashboard", "admin"] },
    "balance-window": { term: "Balance window", definition: "Organization setting for alert periods, window length, band rule, and width. Saved from the Balance report header.", modules: ["admin", "dashboard"] },
    insights: { term: "Insights", definition: "Management view of spend, stock value, waste, excess, expiry, and supplier price, calculated when you open the page.", modules: ["insights", "admin"] },
    director: { term: "Director", definition: "Role that sees Insights, including money, and cannot change operational data.", modules: ["insights", "getting-started"] },
    "data-scope": { term: "Scope", definition: "The part of the organization a person may see in Insights. Filters can narrow it and cannot widen it.", modules: ["insights", "admin"] },
    "scope-rule": { term: "Scope rule", definition: "A site, barn, stage, category, product, or supplier limit on someone's scope. Rules in one dimension combine; rules across dimensions all apply.", modules: ["insights", "admin"] },
    "committed-spend": { term: "Committed spend", definition: "Quantity × agreed price on confirmed purchase-order lines. Cancelled lines are excluded.", modules: ["insights"] },
    "received-spend": { term: "Received spend", definition: "Quantity × actual price on receipts.", modules: ["insights"] },
    "lot-cost": { term: "Lot cost", definition: "The unit price recorded when the lot was received.", modules: ["insights", "ledger"] },
    "consumed-cost": { term: "Consumed cost", definition: "Consumed quantity × lot cost.", modules: ["insights"] },
    "days-of-cover": { term: "Days of cover", definition: "How many days stock lasts at recent average daily use.", modules: ["insights"] },
    "excess-stock": { term: "Excess", definition: "Stock beyond the maximum cover. Its value is money tied up beyond need.", modules: ["insights"] },
    "waste-rate": { term: "Waste rate", definition: "Waste cost ÷ (consumed cost + waste cost).", modules: ["insights"] },
    ppv: { term: "Price variance", definition: "(Paid price − agreed price) × received quantity, same currency only.", modules: ["insights"] },
    "supplier-lead-time": { term: "Supplier lead time", definition: "Days from order confirmation to first receipt. Admin compares it with the stock-policy lead time through `lead_time_tolerance_pct`.", modules: ["admin", "insights"] },
    "fill-rate": { term: "Fill rate", definition: "Received ÷ ordered for orders confirmed long enough ago. The grace period is the Admin setting `fill_rate_grace_days`.", modules: ["admin", "insights"] },
    "expiry-bucket": { term: "Expiry window", definition: "A number of days ahead used to group expiring stock.", modules: ["insights", "compliance"] },
    provenance: { term: "Origin", definition: "Where a threshold comes from: organization, site, category, product, or scenario.", modules: ["insights", "admin"] },
    override: { term: "Override", definition: "A threshold for a site, category, or product that replaces the organization default there.", modules: ["admin", "insights"] },
    "saved-view": { term: "Saved view", definition: "A named set of Insights filters stored for you. An administrator can share it with the organization.", modules: ["insights"] },
    "inventory-count": { term: "Inventory count", definition: "Physical count compared with ledger stock; variances above tolerance need an approver. Handled server-side; no workbench screen yet.", modules: ["getting-started"] },
    "idempotency-key": { term: "Submit key (idempotency)", definition: "Hidden key sent with each save so retries never write twice. Reusing it with different data returns `IDEMPOTENCY_KEY_CONFLICT`.", modules: ["getting-started"] },
    "module-flag": { term: "Module switch", definition: "Organization setting that turns an optional module on or off for everyone.", modules: ["admin", "getting-started"] },
    "global-search": { term: "Global search", definition: "Header search across items, transactions, orders, and requests in your granted locations. Shortcut `/`.", modules: ["getting-started"] },
    "txn-id": { term: "txn id", definition: "Full id of a ledger transaction, shown after receive, consume, and transfer. Used to find or correct a movement.", modules: ["ledger", "consume", "transfers"] },
    uuid: { term: "UUID", definition: "36-character unique identifier. Lists show the first 8 characters.", example: "`3f2a9c1e-…`", modules: ["getting-started", "transfers", "ledger"] },
  },
};
