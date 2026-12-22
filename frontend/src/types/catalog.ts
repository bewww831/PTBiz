export type ItemType = "product" | "service";

export interface BaseRecord {
  id: string;
  created_at: string;
  updated_at: string;
  is_active: boolean;
}

// Categories

export interface Category extends BaseRecord {
  name: string;
  description: string | null;
}

export interface CategoryCreate {
  name: string;
  description?: string | null;
}

export interface CategoryUpdate {
  name?: string;
  description?: string | null;
  is_active?: boolean;
}

// Global unit definitions

export interface Unit extends BaseRecord {
  code: string;
  name_th: string;
  name_en: string;
}

export interface UnitCreate {
  code: string;
  name_th: string;
  name_en: string;
}

export interface UnitUpdate {
  code?: string;
  name_th?: string;
  name_en?: string;
  is_active?: boolean;
}

// Catalogue items

export interface CatalogItem extends BaseRecord {
  code: string;
  name: string;
  item_type: ItemType;
  category_id: string | null;
  description: string | null;
}

export interface CatalogItemUpdate {
  code?: string;
  name?: string;
  category_id?: string | null;
  description?: string | null;
  is_active?: boolean;
}

// Product-specific packaging

export interface CatalogItemUnit extends BaseRecord {
  catalog_item_id: string;
  unit_id: string;
  packaging_code: string;
  parent_item_unit_id: string | null;
  quantity_per_parent: number;
  base_quantity: number;
  selling_price: string | null;
  is_sellable: boolean;
}

export interface CatalogItemUnitCreate {
  unit_id: string;
  packaging_code: string;
  parent_item_unit_id?: string | null;
  quantity_per_parent?: number;
  selling_price?: string | null;
  is_sellable?: boolean;
}

export interface CatalogItemUnitUpdate {
  unit_id?: string;
  packaging_code?: string;
  parent_item_unit_id?: string | null;
  quantity_per_parent?: number;
  selling_price?: string | null;
  is_sellable?: boolean;
  is_active?: boolean;
}

// Atomic catalogue creation

export interface PackagingCreate {
  unit_id: string;
  packaging_code: string;
  parent_packaging_code?: string | null;
  quantity_per_parent?: number;
  selling_price?: string | null;
  is_sellable?: boolean;
}

export interface CatalogItemFullCreate {
  code: string;
  name: string;
  item_type: ItemType;
  category_id?: string | null;
  description?: string | null;
  units: PackagingCreate[];
}

export interface CatalogItemFull extends CatalogItem {
  units: CatalogItemUnit[];
}

// Catalogue filters

export interface CatalogFilters {
  item_type?: ItemType;
  category_id?: string;
  search?: string;
  include_inactive?: boolean;
  skip?: number;
  limit?: number;
}