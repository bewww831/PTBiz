import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import {
  getCategories,
  getCategory,
  createCategory,
  updateCategory,
} from "@/services/category.service";

import type {
  CategoryCreate,
  CategoryUpdate,
} from "@/types/catalog";

export const categoryKeys = {
  all: ["categories"] as const,

  lists: () =>
    [...categoryKeys.all, "list"] as const,

  list: (includeInactive: boolean) =>
    [
      ...categoryKeys.lists(),
      includeInactive,
    ] as const,

  detail: (categoryId: string) =>
    [
      ...categoryKeys.all,
      "detail",
      categoryId,
    ] as const,
};

export function useCategories(
  includeInactive = false,
) {
  return useQuery({
    queryKey: categoryKeys.list(includeInactive),
    queryFn: () => getCategories(includeInactive),
  });
}

export function useCategory(categoryId: string) {
  return useQuery({
    queryKey: categoryKeys.detail(categoryId),
    queryFn: () => getCategory(categoryId),
    enabled: Boolean(categoryId),
  });
}

export function useCreateCategory() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: CategoryCreate) =>
      createCategory(data),

    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: categoryKeys.all,
      });
    },
  });
}

export function useUpdateCategory() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      categoryId,
      data,
    }: {
      categoryId: string;
      data: CategoryUpdate;
    }) => updateCategory(categoryId, data),

    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: categoryKeys.all,
      });
    },
  });
}