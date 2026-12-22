import { useState } from "react";
import ProductCreateDialog from "./ProductCreateDialog";
import ProductDetailsDialog from "./ProductDetailsDialog";
import ProductEditDialog from "./ProductEditDialog";

import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Package,
  RefreshCw,
  Search,
  Eye,
  Pencil,
} from "lucide-react";

import PageHeader from "@/components/shared/PageHeader";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

import { useCatalogItems } from "@/hooks/useCatalog";
import { useCategories } from "@/hooks/useCategories";
import { useDebounce } from "@/hooks/useDebounce";

import { getApiErrorMessage } from "@/utils/apiError";

const PAGE_SIZE = 25;

type StatusFilter = "active" | "all";

export default function ProductsPage() {
  const [search, setSearch] = useState("");
  const [categoryId, setCategoryId] = useState("all");
  const [statusFilter, setStatusFilter] =
    useState<StatusFilter>("active");
  const [page, setPage] = useState(0);
  const [selectedProductId, setSelectedProductId] = useState("");
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [editOpen, setEditOpen] = useState(false);

  const debouncedSearch = useDebounce(search, 300);

  const categoriesQuery = useCategories(true);

  const productsQuery = useCatalogItems({
    item_type: "product",
    search: debouncedSearch.trim() || undefined,
    category_id:
      categoryId === "all" ? undefined : categoryId,
    include_inactive: statusFilter === "all",
    skip: page * PAGE_SIZE,
    limit: PAGE_SIZE + 1,
  });

  const categories = categoriesQuery.data ?? [];

  const categoryMap = new Map(
    categories.map((category) => [
      category.id,
      category.name,
    ]),
  );

  const records = productsQuery.data ?? [];

  const products = records.slice(0, PAGE_SIZE);

  const hasNextPage = records.length > PAGE_SIZE;

  const activeProducts = products.filter(
    (product) => product.is_active,
  ).length;

  function resetFilters() {
    setSearch("");
    setCategoryId("all");
    setStatusFilter("active");
    setPage(0);
  }

  function handleViewProduct(productId: string) {
    setSelectedProductId(productId);
    setEditOpen(false);
    setDetailsOpen(true);
  }

  function handleEditProduct(productId: string) {
    setSelectedProductId(productId);
    setDetailsOpen(false);
    setEditOpen(true);
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Products"
        description="Manage products, packaging and selling prices."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              disabled={productsQuery.isFetching}
              onClick={() => {
                void productsQuery.refetch();
                void categoriesQuery.refetch();
              }}
            >
              <RefreshCw
                className={`mr-2 h-4 w-4 ${
                  productsQuery.isFetching
                    ? "animate-spin"
                    : ""
                }`}
              />
              Refresh
            </Button>

            <ProductCreateDialog />
          </div>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2">
        <Card>
          <CardContent className="flex items-center justify-between p-5">
            <div>
              <p className="text-sm text-muted-foreground">
                Products on this page
              </p>

              <p className="mt-1 text-2xl font-semibold">
                {productsQuery.isSuccess
                  ? products.length
                  : "—"}
              </p>
            </div>

            <div className="rounded-lg bg-[#45B8AC]/10 p-3">
              <Package className="h-5 w-5 text-[#268C82]" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between p-5">
            <div>
              <p className="text-sm text-muted-foreground">
                Active on this page
              </p>

              <p className="mt-1 text-2xl font-semibold">
                {productsQuery.isSuccess
                  ? activeProducts
                  : "—"}
              </p>
            </div>

            <div className="rounded-lg bg-emerald-50 p-3">
              <Package className="h-5 w-5 text-emerald-600" />
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardContent className="space-y-4 p-5">
          <div className="flex flex-col gap-3 lg:flex-row">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />

              <Input
                aria-label="Search products"
                placeholder="Search by product code or name..."
                className="pl-9"
                value={search}
                onChange={(event) => {
                  setSearch(event.target.value);
                  setPage(0);
                }}
              />
            </div>

            <Select
              value={categoryId}
              disabled={categoriesQuery.isPending}
              onValueChange={(value) => {
                setCategoryId(
                  typeof value === "string"
                    ? value
                    : "all",
                );
                setPage(0);
              }}
            >
              <SelectTrigger
                aria-label="Filter by category"
                className="w-full lg:w-[200px]"
              >
                <SelectValue placeholder="Category">
                  {categoryId === "all" ? "All categories" : categoryMap.get(categoryId) ?? "Unknown category"}
                </SelectValue>
              </SelectTrigger>

              <SelectContent>
                <SelectItem value="all">
                  All categories
                </SelectItem>

                {categories.map((category) => (
                  <SelectItem
                    key={category.id}
                    value={category.id}
                  >
                    {category.name}
                    {!category.is_active
                      ? " (Inactive)"
                      : ""}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <Select
              value={statusFilter}
              onValueChange={(value) => {
                if (
                  value === "active" ||
                  value === "all"
                ) {
                  setStatusFilter(value);
                  setPage(0);
                }
              }}
            >
              <SelectTrigger
                aria-label="Filter by status"
                className="w-full lg:w-[160px]"
              >
                <SelectValue>
                  {statusFilter === "active" ? "Active only" : "All statuses"}
                </SelectValue>
              </SelectTrigger>

              <SelectContent>
                <SelectItem value="active">
                  Active only
                </SelectItem>

                <SelectItem value="all">
                  All statuses
                </SelectItem>
              </SelectContent>
            </Select>

            <Button
              variant="ghost"
              onClick={resetFilters}
            >
              Clear filters
            </Button>
          </div>

          {categoriesQuery.isError && (
            <div
              role="alert"
              className="rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800"
            >
              Unable to load categories. Product
              information may be incomplete.
            </div>
          )}

          {productsQuery.isPending ? (
            <div className="space-y-3">
              {Array.from({ length: 5 }).map(
                (_, index) => (
                  <Skeleton
                    key={index}
                    className="h-12 w-full"
                  />
                ),
              )}
            </div>
          ) : productsQuery.isError ? (
            <div
              role="alert"
              className="flex flex-col items-center gap-3 py-12 text-center"
            >
              <AlertCircle className="h-10 w-10 text-destructive" />

              <h3 className="font-semibold">
                Unable to load products
              </h3>

              <p className="max-w-md text-sm text-muted-foreground">
                {getApiErrorMessage(
                  productsQuery.error,
                )}
              </p>

              <Button
                variant="outline"
                onClick={() => {
                  void productsQuery.refetch();
                }}
              >
                Try again
              </Button>
            </div>
          ) : products.length === 0 ? (
            <div className="flex flex-col items-center gap-3 py-12 text-center">
              <Package className="h-12 w-12 text-muted-foreground/50" />

              <h3 className="font-semibold">
                No products found
              </h3>

              <p className="text-sm text-muted-foreground">
                Try changing your search or filters.
              </p>

              <Button
                variant="outline"
                onClick={resetFilters}
              >
                Clear filters
              </Button>
            </div>
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>
                      Product code
                    </TableHead>

                    <TableHead>
                      Product name
                    </TableHead>

                    <TableHead>
                      Category
                    </TableHead>

                    <TableHead>
                      Status
                    </TableHead>

                    <TableHead>
                      Last updated
                    </TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>

                <TableBody>
                  {products.map((product) => (
                    <TableRow key={product.id}>
                      <TableCell className="whitespace-nowrap font-medium">
                        {product.code}
                      </TableCell>

                      <TableCell>
                        {product.name}
                      </TableCell>

                      <TableCell>
                        {product.category_id
                          ? categoryMap.get(
                              product.category_id,
                            ) ?? "Unknown category"
                          : "Uncategorized"}
                      </TableCell>

                      <TableCell>
                        {product.is_active ? (
                          <Badge
                            variant="outline"
                            className="border-emerald-200 bg-emerald-50 text-emerald-700"
                          >
                            Active
                          </Badge>
                        ) : (
                          <Badge variant="secondary">
                            Inactive
                          </Badge>
                        )}
                      </TableCell>

                      <TableCell className="whitespace-nowrap text-muted-foreground">
                        {new Intl.DateTimeFormat(
                          "en-GB",
                          {
                            day: "2-digit",
                            month: "short",
                            year: "numeric",
                            timeZone: "Asia/Bangkok",
                          },
                        ).format(
                          new Date(product.updated_at),
                        )}
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center justify-end gap-1">
                          <Button type="button" variant="ghost" size="sm"
                            title="View product" aria-label={`View ${product.name}`}
                            className="text-[#163653] hover:bg-slate-100"
                            onClick={() => handleViewProduct(product.id)}>
                            <Eye className="h-4 w-4" />
                          </Button>
                          <Button type="button" variant="ghost" size="sm"
                            title="Edit product" aria-label={`Edit ${product.name}`}
                            className="text-[#163653] hover:bg-slate-100"
                            onClick={() => handleEditProduct(product.id)}>
                            <Pencil className="h-4 w-4" />
                          </Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-muted-foreground">
              {productsQuery.isSuccess
                ? `Showing ${products.length} product(s) · Page ${page + 1}`
                : "—"}
            </p>

            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={
                  page === 0 ||
                  productsQuery.isFetching
                }
                onClick={() =>
                  setPage((previous) =>
                    Math.max(0, previous - 1),
                  )
                }
              >
                <ChevronLeft className="h-4 w-4" />
                Previous
              </Button>

              <Button
                variant="outline"
                size="sm"
                disabled={
                  !hasNextPage ||
                  productsQuery.isFetching ||
                  search !== debouncedSearch
                }
                onClick={() =>
                  setPage((previous) => previous + 1)
                }
              >
                Next
                <ChevronRight className="h-4 w-4" />
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
      {selectedProductId && (
        <>
          <ProductDetailsDialog
            productId={selectedProductId}
            open={detailsOpen}
            onOpenChange={setDetailsOpen}
            onEdit={() => handleEditProduct(selectedProductId)}
          />
          <ProductEditDialog
            productId={selectedProductId}
            open={editOpen}
            onOpenChange={setEditOpen}
          />
        </>
      )}
    </div>
  );
}