import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import {
  getCatalogItems,
  getCatalogItem,
  createCatalogItem,
  updateCatalogItem,
  createCatalogItemUnit,
  updateCatalogItemUnit,
} from "@/services/catalog.service";

import type {
  CatalogFilters,
  CatalogItemFullCreate,
  CatalogItemUpdate,
  CatalogItemUnitCreate,
  CatalogItemUnitUpdate,
} from "@/types/catalog";

export const catalogKeys = {
  all: ["catalog"] as const,

  lists: () =>
    [...catalogKeys.all, "list"] as const,

  list: (filters: CatalogFilters) =>
    [...catalogKeys.lists(), filters] as const,

  details: () =>
    [...catalogKeys.all, "detail"] as const,

  detail: (itemId: string) =>
    [...catalogKeys.details(), itemId] as const,
};

export function useCatalogItems(
  filters: CatalogFilters = {},
) {
  return useQuery({
    queryKey: catalogKeys.list(filters),
    queryFn: () => getCatalogItems(filters),
  });
}

export function useCatalogItem(itemId: string) {
  return useQuery({
    queryKey: catalogKeys.detail(itemId),
    queryFn: () => getCatalogItem(itemId),
    enabled: Boolean(itemId),
  });
}

export function useCreateCatalogItem() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: CatalogItemFullCreate) =>
      createCatalogItem(data),

    onSuccess: async (item) => {
      queryClient.setQueryData(
        catalogKeys.detail(item.id),
        item,
      );

      await queryClient.invalidateQueries({
        queryKey: catalogKeys.lists(),
      });
    },
  });
}

export function useUpdateCatalogItem() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      itemId,
      data,
    }: {
      itemId: string;
      data: CatalogItemUpdate;
    }) => updateCatalogItem(itemId, data),

    onSuccess: async (_, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: catalogKeys.lists(),
        }),
        queryClient.invalidateQueries({
          queryKey: catalogKeys.detail(
            variables.itemId,
          ),
        }),
      ]);
    },
  });
}

export function useCreateCatalogItemUnit() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      itemId,
      data,
    }: {
      itemId: string;
      data: CatalogItemUnitCreate;
    }) => createCatalogItemUnit(itemId, data),

    onSuccess: async (_, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: catalogKeys.detail(
            variables.itemId,
          ),
        }),
        queryClient.invalidateQueries({
          queryKey: catalogKeys.lists(),
        }),
      ]);
    },
  });
}

export function useUpdateCatalogItemUnit() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      itemId,
      itemUnitId,
      data,
    }: {
      itemId: string;
      itemUnitId: string;
      data: CatalogItemUnitUpdate;
    }) =>
      updateCatalogItemUnit(
        itemId,
        itemUnitId,
        data,
      ),

    onSuccess: async (_, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: catalogKeys.detail(
            variables.itemId,
          ),
        }),
        queryClient.invalidateQueries({
          queryKey: catalogKeys.lists(),
        }),
      ]);
    },
  });
}