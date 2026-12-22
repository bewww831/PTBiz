import api from "./api";

import type {
  CatalogFilters,
  CatalogItem,
  CatalogItemFull,
  CatalogItemFullCreate,
  CatalogItemUpdate,
  CatalogItemUnit,
  CatalogItemUnitCreate,
  CatalogItemUnitUpdate,
} from "@/types/catalog";

const BASE_PATH = "/catalog-items";

export async function getCatalogItems(
  filters: CatalogFilters = {},
): Promise<CatalogItem[]> {
  const response = await api.get<CatalogItem[]>(
    BASE_PATH,
    {
      params: filters,
    },
  );

  return response.data;
}

export async function getCatalogItem(
  itemId: string,
): Promise<CatalogItemFull> {
  const response = await api.get<CatalogItemFull>(
    `${BASE_PATH}/${itemId}`,
  );

  return response.data;
}

export async function createCatalogItem(
  data: CatalogItemFullCreate,
): Promise<CatalogItemFull> {
  const response = await api.post<CatalogItemFull>(
    BASE_PATH,
    data,
  );

  return response.data;
}

export async function updateCatalogItem(
  itemId: string,
  data: CatalogItemUpdate,
): Promise<CatalogItem> {
  const response = await api.patch<CatalogItem>(
    `${BASE_PATH}/${itemId}`,
    data,
  );

  return response.data;
}

export async function deactivateCatalogItem(
  itemId: string,
): Promise<CatalogItem> {
  return updateCatalogItem(itemId, {
    is_active: false,
  });
}

export async function activateCatalogItem(
  itemId: string,
): Promise<CatalogItem> {
  return updateCatalogItem(itemId, {
    is_active: true,
  });
}

export async function getCatalogItemUnits(
  itemId: string,
  includeInactive = false,
): Promise<CatalogItemUnit[]> {
  const response = await api.get<CatalogItemUnit[]>(
    `${BASE_PATH}/${itemId}/units`,
    {
      params: {
        include_inactive: includeInactive,
      },
    },
  );

  return response.data;
}

export async function getCatalogItemUnit(
  itemId: string,
  itemUnitId: string,
): Promise<CatalogItemUnit> {
  const response = await api.get<CatalogItemUnit>(
    `${BASE_PATH}/${itemId}/units/${itemUnitId}`,
  );

  return response.data;
}

export async function createCatalogItemUnit(
  itemId: string,
  data: CatalogItemUnitCreate,
): Promise<CatalogItemUnit> {
  const response = await api.post<CatalogItemUnit>(
    `${BASE_PATH}/${itemId}/units`,
    data,
  );

  return response.data;
}

export async function updateCatalogItemUnit(
  itemId: string,
  itemUnitId: string,
  data: CatalogItemUnitUpdate,
): Promise<CatalogItemUnit> {
  const response = await api.patch<CatalogItemUnit>(
    `${BASE_PATH}/${itemId}/units/${itemUnitId}`,
    data,
  );

  return response.data;
}

export async function deactivateCatalogItemUnit(
  itemId: string,
  itemUnitId: string,
): Promise<CatalogItemUnit> {
  return updateCatalogItemUnit(itemId, itemUnitId, {
    is_active: false,
  });
}

export async function activateCatalogItemUnit(
  itemId: string,
  itemUnitId: string,
): Promise<CatalogItemUnit> {
  return updateCatalogItemUnit(itemId, itemUnitId, {
    is_active: true,
  });
}