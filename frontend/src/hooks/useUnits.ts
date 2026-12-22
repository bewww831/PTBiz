import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import {
  getUnits,
  getUnit,
  createUnit,
  updateUnit,
} from "@/services/unit.service";

import type {
  UnitCreate,
  UnitUpdate,
} from "@/types/catalog";

export const unitKeys = {
  all: ["units"] as const,

  lists: () =>
    [...unitKeys.all, "list"] as const,

  list: (includeInactive: boolean) =>
    [
      ...unitKeys.lists(),
      includeInactive,
    ] as const,

  detail: (unitId: string) =>
    [...unitKeys.all, "detail", unitId] as const,
};

export function useUnits(
  includeInactive = false,
) {
  return useQuery({
    queryKey: unitKeys.list(includeInactive),
    queryFn: () => getUnits(includeInactive),
  });
}

export function useUnit(unitId: string) {
  return useQuery({
    queryKey: unitKeys.detail(unitId),
    queryFn: () => getUnit(unitId),
    enabled: Boolean(unitId),
  });
}

export function useCreateUnit() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: UnitCreate) =>
      createUnit(data),

    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: unitKeys.all,
      });
    },
  });
}

export function useUpdateUnit() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      unitId,
      data,
    }: {
      unitId: string;
      data: UnitUpdate;
    }) => updateUnit(unitId, data),

    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: unitKeys.all,
      });
    },
  });
}