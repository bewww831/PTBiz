import api from "./api";

import type {
  Unit,
  UnitCreate,
  UnitUpdate,
} from "@/types/catalog";

const BASE_PATH = "/units";

export async function getUnits(
  includeInactive = false,
): Promise<Unit[]> {
  const response = await api.get<Unit[]>(
    BASE_PATH,
    {
      params: {
        include_inactive: includeInactive,
      },
    },
  );

  return response.data;
}

export async function getUnit(
  unitId: string,
): Promise<Unit> {
  const response = await api.get<Unit>(
    `${BASE_PATH}/${unitId}`,
  );

  return response.data;
}

export async function createUnit(
  data: UnitCreate,
): Promise<Unit> {
  const response = await api.post<Unit>(
    BASE_PATH,
    data,
  );

  return response.data;
}

export async function updateUnit(
  unitId: string,
  data: UnitUpdate,
): Promise<Unit> {
  const response = await api.patch<Unit>(
    `${BASE_PATH}/${unitId}`,
    data,
  );

  return response.data;
}

export async function deactivateUnit(
  unitId: string,
): Promise<Unit> {
  return updateUnit(unitId, {
    is_active: false,
  });
}

export async function activateUnit(
  unitId: string,
): Promise<Unit> {
  return updateUnit(unitId, {
    is_active: true,
  });
}