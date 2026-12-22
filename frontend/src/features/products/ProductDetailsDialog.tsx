import {
  AlertCircle,
  Eye,
  Loader2,
  Package,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

import { useCatalogItem } from "@/hooks/useCatalog";
import { useCategories } from "@/hooks/useCategories";
import { useUnits } from "@/hooks/useUnits";

import { getApiErrorMessage } from "@/utils/apiError";

interface ProductDetailsDialogProps {
  productId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onEdit: () => void;
}

function formatPrice(price: string | null) {
  if (price === null) {
    return "—";
  }

  return new Intl.NumberFormat("en-TH", {
    style: "currency",
    currency: "THB",
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
  }).format(Number(price));
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat("en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Bangkok",
  }).format(new Date(value));
}

export default function ProductDetailsDialog({
  productId,
  open,
  onOpenChange,
  onEdit,
}: ProductDetailsDialogProps) {
  const productQuery = useCatalogItem(
    open ? productId : "",
  );

  const categoriesQuery = useCategories(true);
  const unitsQuery = useUnits(true);

  const product = productQuery.data;

  const categories = categoriesQuery.data ?? [];
  const units = unitsQuery.data ?? [];

  const categoryName = product?.category_id
    ? categories.find(
        (category) =>
          category.id === product.category_id,
      )?.name ?? "Unknown category"
    : "Uncategorized";

  const baseUnit = product?.units.find(
    (unit) => !unit.parent_item_unit_id,
  );

  const baseUnitName = units.find(
    (unit) => unit.id === baseUnit?.unit_id,
  )?.name_th ?? "Base unit";

  const packagingUnits = [
    ...(product?.units ?? []),
  ].sort(
    (first, second) =>
      first.base_quantity -
      second.base_quantity,
  );

  const isLoading =
    productQuery.isPending ||
    categoriesQuery.isPending ||
    unitsQuery.isPending;

  const hasError =
    productQuery.isError ||
    categoriesQuery.isError ||
    unitsQuery.isError;

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
    >
      <DialogContent className="max-h-[90dvh] w-[95vw] overflow-y-auto border border-slate-200 bg-white text-slate-900 shadow-2xl sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-[#163653]">
            <Eye className="h-5 w-5" />
            Product details
          </DialogTitle>

          <DialogDescription className="text-slate-500">
            View product information, packaging
            configurations and selling prices.
          </DialogDescription>
        </DialogHeader>

        {isLoading ? (
          <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500">
            <Loader2 className="h-5 w-5 animate-spin" />
            Loading product information...
          </div>
        ) : hasError ? (
          <div className="space-y-4">
            <div className="flex items-start gap-2 rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-700">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />

              {getApiErrorMessage(
                productQuery.error ??
                  categoriesQuery.error ??
                  unitsQuery.error,
              )}
            </div>

            <Button
              variant="outline"
              onClick={() => {
                void productQuery.refetch();
                void categoriesQuery.refetch();
                void unitsQuery.refetch();
              }}
            >
              Try again
            </Button>
          </div>
        ) : product ? (
          <div className="space-y-6">
            <section className="rounded-lg border border-slate-200 bg-slate-50 p-4">
              <div className="flex items-start justify-between gap-4">
                <div className="flex items-start gap-3">
                  <div className="rounded-lg bg-white p-3 text-[#163653]">
                    <Package className="h-6 w-6" />
                  </div>

                  <div>
                    <p className="text-sm text-slate-500">
                      {product.code}
                    </p>

                    <h2 className="mt-1 text-xl font-semibold text-[#163653]">
                      {product.name}
                    </h2>
                  </div>
                </div>

                <Badge
                  className={
                    product.is_active
                      ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                      : "border-slate-200 bg-slate-100 text-slate-600"
                  }
                >
                  {product.is_active
                    ? "Active"
                    : "Inactive"}
                </Badge>
              </div>
            </section>

            <section className="space-y-4">
              <h3 className="text-sm font-semibold text-[#163653]">
                Product information
              </h3>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <p className="text-xs text-slate-500">
                    Product code
                  </p>

                  <p className="mt-1 text-sm font-medium">
                    {product.code}
                  </p>
                </div>

                <div>
                  <p className="text-xs text-slate-500">
                    Category
                  </p>

                  <p className="mt-1 text-sm font-medium">
                    {categoryName}
                  </p>
                </div>

                <div>
                  <p className="text-xs text-slate-500">
                    Created
                  </p>

                  <p className="mt-1 text-sm">
                    {formatDate(product.created_at)}
                  </p>
                </div>

                <div>
                  <p className="text-xs text-slate-500">
                    Last updated
                  </p>

                  <p className="mt-1 text-sm">
                    {formatDate(product.updated_at)}
                  </p>
                </div>
              </div>

              <div>
                <p className="text-xs text-slate-500">
                  Description
                </p>

                <p className="mt-1 whitespace-pre-wrap text-sm">
                  {product.description ||
                    "No description provided."}
                </p>
              </div>
            </section>

            <section className="space-y-3 border-t border-slate-200 pt-5">
              <h3 className="text-sm font-semibold text-[#163653]">
                Packaging and selling prices
              </h3>

              <p className="text-xs text-slate-500">
                Base unit: {baseUnitName}
              </p>

              <div className="overflow-x-auto rounded-lg border border-slate-200">
                <Table>
                  <TableHeader className="bg-slate-100">
                    <TableRow>
                      <TableHead>Unit</TableHead>

                      <TableHead>
                        Configuration
                      </TableHead>

                      <TableHead>
                        Base quantity
                      </TableHead>

                      <TableHead className="text-right">
                        Selling price
                      </TableHead>

                      <TableHead>Status</TableHead>
                    </TableRow>
                  </TableHeader>

                  <TableBody>
                    {packagingUnits.map(
                      (packaging) => {
                        const unit = units.find(
                          (item) =>
                            item.id ===
                            packaging.unit_id,
                        );

                        const parent =
                          packagingUnits.find(
                            (item) =>
                              item.id ===
                              packaging.parent_item_unit_id,
                          );

                        const parentUnit =
                          units.find(
                            (item) =>
                              item.id ===
                              parent?.unit_id,
                          );

                        return (
                          <TableRow
                            key={packaging.id}
                            className="border-slate-200"
                          >
                            <TableCell>
                              <p className="font-medium">
                                {unit?.name_th ??
                                  "Unknown unit"}
                              </p>

                              <p className="text-xs text-slate-400">
                                {
                                  packaging.packaging_code
                                }
                              </p>
                            </TableCell>

                            <TableCell>
                              {parent
                                ? `${packaging.quantity_per_parent} ${parentUnit?.name_th ?? "units"}`
                                : "Base unit"}
                            </TableCell>

                            <TableCell>
                              {packaging.base_quantity.toLocaleString()}{" "}
                              {baseUnitName}
                            </TableCell>

                            <TableCell className="text-right font-medium">
                              {formatPrice(
                                packaging.selling_price,
                              )}
                            </TableCell>

                            <TableCell>
                              <Badge
                                className={
                                  !packaging.is_active
                                    ? "bg-slate-100 text-slate-600"
                                    : packaging.is_sellable
                                      ? "bg-emerald-50 text-emerald-700"
                                      : "bg-amber-50 text-amber-700"
                                }
                              >
                                {!packaging.is_active
                                  ? "Inactive"
                                  : packaging.is_sellable
                                    ? "Sellable"
                                    : "Internal only"}
                              </Badge>
                            </TableCell>
                          </TableRow>
                        );
                      },
                    )}

                    {packagingUnits.length === 0 && (
                      <TableRow>
                        <TableCell
                          colSpan={5}
                          className="py-8 text-center text-slate-500"
                        >
                          No packaging units found.
                        </TableCell>
                      </TableRow>
                    )}
                  </TableBody>
                </Table>
              </div>
            </section>

            <div className="flex justify-end gap-2 border-t border-slate-200 pt-4">
              <Button
                variant="outline"
                className="border-slate-300 bg-white"
                onClick={() =>
                  onOpenChange(false)
                }
              >
                Close
              </Button>

              <Button
                className="bg-[#163653] text-white hover:bg-[#20496D]"
                onClick={onEdit}
              >
                Edit Product
              </Button>
            </div>
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}