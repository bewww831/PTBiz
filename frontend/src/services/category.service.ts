import api from "./api";

import type {
  Category,
  CategoryCreate,
  CategoryUpdate,
} from "@/types/catalog";

const BASE_PATH = "/categories";

export async function getCategories(
  includeInactive = false,
): Promise<Category[]> {
  const response = await api.get<Category[]>(
    BASE_PATH,
    {
      params: {
        include_inactive: includeInactive,
      },
    },
  );

  return response.data;
}

export async function getCategory(
  categoryId: string,
): Promise<Category> {
  const response = await api.get<Category>(
    `${BASE_PATH}/${categoryId}`,
  );

  return response.data;
}

export async function createCategory(
  data: CategoryCreate,
): Promise<Category> {
  const response = await api.post<Category>(
    BASE_PATH,
    data,
  );

  return response.data;
}

export async function updateCategory(
  categoryId: string,
  data: CategoryUpdate,
): Promise<Category> {
  const response = await api.patch<Category>(
    `${BASE_PATH}/${categoryId}`,
    data,
  );

  return response.data;
}

export async function deactivateCategory(
  categoryId: string,
): Promise<Category> {
  return updateCategory(categoryId, {
    is_active: false,
  });
}

export async function activateCategory(
  categoryId: string,
): Promise<Category> {
  return updateCategory(categoryId, {
    is_active: true,
  });
}