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
  requires_vfd?: boolean | null;
  withdrawal_days?: number | null;
  storage_condition?: string | null;
  medical?: {
    requires_vfd?: boolean;
    withdrawal_days?: number;
    storage_condition?: string;
    controlled_schedule?: string | null;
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
