export type SiteRoleGrant = {
  role_code: string;
  site_id: string;
};

export type AuthContext = {
  tenant_id: string;
  user_id: string;
  email: string;
  role_codes: string[];
  site_role_grants: SiteRoleGrant[];
};

export type TenantSettings = {
  pen_bin_hierarchy_enabled: boolean;
  compliance_module_enabled: boolean;
  replenishment_module_enabled: boolean;
  transfers_module_enabled: boolean;
  ledger_module_enabled: boolean;
  feed_mill_module_enabled: boolean;
  count_variance_tolerance: string;
  count_approver_threshold: string | null;
  count_stale_days: number;
};

export type BinNode = {
  id: string;
  code: string;
  name: string;
  is_active: boolean;
  capacity_quantity?: string | null;
  capacity_uom?: string | null;
};

export type PenNode = {
  id: string;
  code: string;
  name: string;
  is_active: boolean;
  bins: BinNode[];
};

export type BarnNode = {
  id: string;
  code: string;
  name: string;
  is_active: boolean;
  pens: PenNode[];
};

export type SiteNode = {
  id: string;
  code: string;
  name: string;
  timezone: string;
  country_code?: string | null;
  is_active: boolean;
  barns: BarnNode[];
};

export type LocationTree = {
  sites: SiteNode[];
};

export type InventoryItem = {
  id: string;
  code: string;
  name: string;
  item_class: string;
  base_uom: string;
  is_active: boolean;
  presentation?: string | null;
  stage_applicability?: string | null;
  supplier_sku?: string | null;
  supplier_id?: string | null;
  unit_price?: string | null;
  currency?: string | null;
  reference_product_id?: string | null;
  requires_vfd?: boolean | null;
  withdrawal_days?: number | null;
  storage_condition?: string | null;
  medical?: {
    requires_vfd?: boolean;
    withdrawal_days?: number;
    storage_condition?: string;
    controlled_schedule?: string | null;
    active_ingredient?: string | null;
  } | null;
};

export type StockOnHand = {
  item_id: string;
  bin_id: string;
  quantity: string;
  quantity_uom: string | null;
};

export type BinContents = {
  bin_id: string;
  lines: Array<{
    item_id: string;
    quantity: string;
    quantity_uom: string | null;
  }>;
};
