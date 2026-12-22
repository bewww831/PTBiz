import { useState } from "react";
import ProductPackagingEditor from "./ProductPackagingEditor";
import type { FormEvent } from "react";

import {
  AlertCircle,
  Loader2,
  Pencil,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

import {
  useCatalogItem,
  useUpdateCatalogItem,
} from "@/hooks/useCatalog";

import { useCategories } from "@/hooks/useCategories";

import { getApiErrorMessage } from "@/utils/apiError";

import type {
  CatalogItem,
  CatalogItemUpdate,
} from "@/types/catalog";

interface ProductEditDialogProps {
  productId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

interface ProductEditFormProps {
  product: CatalogItem;
  onClose: () => void;
}

function ProductEditForm({
  product,
  onClose,
}: ProductEditFormProps) {
  const [code, setCode] = useState(
    product.code,
  );

  const [name, setName] = useState(
    product.name,
  );

  const [categoryId, setCategoryId] =
    useState(
      product.category_id ?? "none",
    );

  const [description, setDescription] =
    useState(product.description ?? "");

  const [isActive, setIsActive] = useState(
    product.is_active,
  );

  const [error, setError] = useState("");

  const categoriesQuery =
    useCategories(true);

  const updateProduct =
    useUpdateCatalogItem();

  const categories =
    categoriesQuery.data ?? [];

  const availableCategories =
    categories.filter(
      (category) =>
        category.is_active ||
        category.id === product.category_id,
    );

  const selectedCategory =
    categories.find(
      (category) =>
        category.id === categoryId,
    );

  const hasChanges =
    code.trim().toUpperCase() !==
      product.code ||
    name.trim() !== product.name ||
    (categoryId === "none"
      ? null
      : categoryId) !==
      product.category_id ||
    (description.trim() || null) !==
      product.description ||
    isActive !== product.is_active;

  async function handleSubmit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (updateProduct.isPending) {
      return;
    }

    setError("");

    if (!code.trim()) {
      setError("Product code is required.");
      return;
    }

    if (!name.trim()) {
      setError("Product name is required.");
      return;
    }

    if (code.trim().length > 50) {
      setError(
        "Product code must not exceed 50 characters.",
      );
      return;
    }

    if (name.trim().length > 255) {
      setError(
        "Product name must not exceed 255 characters.",
      );
      return;
    }

    if (description.trim().length > 5000) {
      setError(
        "Description must not exceed 5000 characters.",
      );
      return;
    }

    const nextCategoryId =
      categoryId === "none"
        ? null
        : categoryId;

    if (
      nextCategoryId !==
        product.category_id &&
      nextCategoryId !== null &&
      !selectedCategory?.is_active
    ) {
      setError(
        "Please select an active category.",
      );
      return;
    }

    const payload: CatalogItemUpdate = {};

    const nextCode =
      code.trim().toUpperCase();

    const nextName = name.trim();

    const nextDescription =
      description.trim() || null;

    if (nextCode !== product.code) {
      payload.code = nextCode;
    }

    if (nextName !== product.name) {
      payload.name = nextName;
    }

    if (
      nextCategoryId !== product.category_id
    ) {
      payload.category_id = nextCategoryId;
    }

    if (
      nextDescription !== product.description
    ) {
      payload.description = nextDescription;
    }

    if (isActive !== product.is_active) {
      payload.is_active = isActive;
    }

    if (Object.keys(payload).length === 0) {
      onClose();
      return;
    }

    try {
      await updateProduct.mutateAsync({
        itemId: product.id,
        data: payload,
      });

      onClose();
    } catch (requestError) {
      setError(
        getApiErrorMessage(requestError),
      );
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="space-y-5"
    >
      <fieldset
        disabled={updateProduct.isPending}
        className="min-w-0 space-y-5"
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="edit-product-code">
              Product code *
            </Label>

            <Input
              id="edit-product-code"
              className="border-slate-300 bg-white text-slate-900"
              value={code}
              maxLength={50}
              required
              onChange={(event) =>
                setCode(event.target.value)
              }
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="edit-product-name">
              Product name *
            </Label>

            <Input
              id="edit-product-name"
              className="border-slate-300 bg-white text-slate-900"
              value={name}
              maxLength={255}
              required
              onChange={(event) =>
                setName(event.target.value)
              }
            />
          </div>
        </div>

        <div className="space-y-2">
          <Label>Category</Label>

          <Select
            value={categoryId}
            disabled={
              updateProduct.isPending ||
              categoriesQuery.isPending ||
              categoriesQuery.isError
            }
            onValueChange={(value) =>
              setCategoryId(
                typeof value === "string"
                  ? value
                  : "none",
              )
            }
          >
            <SelectTrigger
              aria-label="Product category"
              className="w-full"
            >
              <SelectValue placeholder="Select category">
                {categoryId === "none"
                  ? "Uncategorized"
                  : selectedCategory?.name ??
                    "Unknown category"}
              </SelectValue>
            </SelectTrigger>

            <SelectContent>
              <SelectItem value="none">
                Uncategorized
              </SelectItem>

              {availableCategories.map(
                (category) => (
                  <SelectItem
                    key={category.id}
                    value={category.id}
                  >
                    {category.name}
                    {!category.is_active
                      ? " (Inactive)"
                      : ""}
                  </SelectItem>
                ),
              )}
            </SelectContent>
          </Select>

          {categoriesQuery.isError && (
            <p className="text-xs text-red-600">
              Categories could not be loaded.
              The existing category will be
              preserved.
            </p>
          )}
        </div>

        <div className="space-y-2">
          <Label htmlFor="edit-product-description">
            Description
          </Label>

          <textarea
            id="edit-product-description"
            className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            value={description}
            rows={4}
            maxLength={5000}
            onChange={(event) =>
              setDescription(
                event.target.value,
              )
            }
          />
        </div>

        <section className="space-y-3 border-t border-slate-200 pt-4">
          <h3 className="text-sm font-semibold text-[#163653]">
            Product status
          </h3>

          <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
            <label className="flex cursor-pointer items-center gap-3">
              <input
                type="checkbox"
                checked={isActive}
                className="h-4 w-4 accent-[#163653]"
                onChange={(event) =>
                  setIsActive(
                    event.target.checked,
                  )
                }
              />

              <span className="text-sm font-medium">
                Product is active
              </span>
            </label>

            <p className="mt-2 text-xs text-slate-500">
              Inactive products are hidden from
              the active product list. Their
              existing records are preserved.
            </p>
          </div>

          {!isActive &&
            product.is_active && (
              <div className="flex items-start gap-2 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />

                Saving these changes will
                deactivate this product.
              </div>
            )}
        </section>
      </fieldset>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />

          {error}
        </div>
      )}

      <div className="flex justify-end gap-2 border-t border-slate-200 pt-4">
        <Button
          type="button"
          variant="outline"
          disabled={updateProduct.isPending}
          className="border-slate-300 bg-white"
          onClick={onClose}
        >
          Cancel
        </Button>

        <Button
          type="submit"
          disabled={
            updateProduct.isPending ||
            !hasChanges
          }
          className="bg-[#163653] text-white hover:bg-[#20496D]"
        >
          {updateProduct.isPending ? (
            <>
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Saving...
            </>
          ) : (
            "Save Changes"
          )}
        </Button>
      </div>
    </form>
  );
}

export default function ProductEditDialog({
  productId,
  open,
  onOpenChange,
}: ProductEditDialogProps) {
  const [tab, setTab] = useState<"information" | "packaging">("information");
  const [busy, setBusy] = useState(false);
  const productQuery = useCatalogItem(
    open ? productId : "",
  );
  function handleClose(next: boolean) {
    if (busy) return;
    if (!next) setTab("information");
    onOpenChange(next);
  }

  return (
    <Dialog
      open={open}
      onOpenChange={handleClose}
    >
      <DialogContent className="max-h-[90dvh] w-[95vw] overflow-y-auto border border-slate-200 bg-white text-slate-900 shadow-2xl sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-[#163653]">
            <Pencil className="h-5 w-5" />
            Edit Product
          </DialogTitle>

          <DialogDescription className="text-slate-500">
            Update product information and
            availability.
          </DialogDescription>
        </DialogHeader>

        {productQuery.isPending ? (
          <div className="flex items-center justify-center gap-2 py-10 text-sm text-slate-500">
            <Loader2 className="h-5 w-5 animate-spin" />
            Loading product...
          </div>
        ) : productQuery.isError ? (
          <div className="space-y-3">
            <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
              {getApiErrorMessage(
                productQuery.error,
              )}
            </div>

            <Button
              variant="outline"
              onClick={() =>
                void productQuery.refetch()
              }
            >
              Try again
            </Button>
          </div>
        ) : open && productQuery.data ? (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2 rounded-lg bg-slate-100 p-1">
              <Button type="button" disabled={busy} variant={tab === "information" ? "default" : "ghost"} onClick={() => setTab("information")}>Product information</Button>
              <Button type="button" disabled={busy} variant={tab === "packaging" ? "default" : "ghost"} onClick={() => setTab("packaging")}>Packaging &amp; prices</Button>
            </div>
            <div hidden={tab !== "information"}>
              <ProductEditForm key={productQuery.data.id} product={productQuery.data} onClose={() => handleClose(false)} />
            </div>
            <div hidden={tab !== "packaging"}>
              <ProductPackagingEditor key={productQuery.data.id} product={productQuery.data} onBusy={setBusy} />
            </div>
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}