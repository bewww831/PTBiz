import { useState } from "react";
import type { FormEvent } from "react";

import {
  AlertCircle,
  Loader2,
  Plus,
  Trash2,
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
  DialogTrigger,
} from "@/components/ui/dialog";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

import { useCategories } from "@/hooks/useCategories";
import { useUnits } from "@/hooks/useUnits";
import { useCreateCatalogItem } from "@/hooks/useCatalog";

import { getApiErrorMessage } from "@/utils/apiError";

import type {
  CatalogItemFullCreate,
} from "@/types/catalog";

const MAX_QUANTITY = 2_147_483_647;
const MAX_UNITS = 50;

const INPUT_CLASS =
  "border-slate-300 bg-white text-slate-900";

const SELECT_TRIGGER_CLASS =
  "w-full border-slate-300 bg-white text-slate-900";

const SELECT_CONTENT_CLASS =
  "border border-slate-200 bg-white text-slate-900 shadow-lg";

interface PackagingRow {
  id: string;
  unitId: string;
  parentId: string;
  quantity: string;
  sellingPrice: string;
  isSellable: boolean;
}

function createPackagingRow(
  parentId = "",
): PackagingRow {
  return {
    id: crypto.randomUUID(),
    unitId: "",
    parentId,
    quantity: "1",
    sellingPrice: "",
    isSellable: true,
  };
}

function calculateBaseQuantity(
  row: PackagingRow,
  rows: PackagingRow[],
  visited = new Set<string>(),
): number | null {
  if (visited.has(row.id)) {
    return null;
  }

  if (!/^[0-9]+$/.test(row.quantity)) {
    return null;
  }

  const quantity = Number(row.quantity);

  if (
    !Number.isInteger(quantity) ||
    quantity < 1 ||
    quantity > MAX_QUANTITY
  ) {
    return null;
  }

  if (!row.parentId) {
    return quantity === 1 ? 1 : null;
  }

  const parent = rows.find(
    (item) => item.id === row.parentId,
  );

  if (!parent) {
    return null;
  }

  const nextVisited = new Set(visited);
  nextVisited.add(row.id);

  const parentQuantity = calculateBaseQuantity(
    parent,
    rows,
    nextVisited,
  );

  if (parentQuantity === null) {
    return null;
  }

  const result = parentQuantity * quantity;

  if (
    !Number.isSafeInteger(result) ||
    result > MAX_QUANTITY
  ) {
    return null;
  }

  return result;
}

export default function ProductCreateDialog() {
  const [open, setOpen] = useState(false);

  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [categoryId, setCategoryId] =
    useState("none");

  const [description, setDescription] =
    useState("");

  const [rows, setRows] = useState<
    PackagingRow[]
  >(() => [createPackagingRow()]);

  const [error, setError] = useState("");

  const categoriesQuery = useCategories();
  const unitsQuery = useUnits();

  const createProduct = useCreateCatalogItem();

  const categories = categoriesQuery.data ?? [];
  const units = unitsQuery.data ?? [];

  function getUnitName(unitId: string): string {
    return (
      units.find((unit) => unit.id === unitId)
        ?.name_th ?? "Select unit"
    );
  }

  function generatePackagingCodes(): Map<
    string,
    string
  > {
    const codes = new Map<string, string>();
    const usedCodes = new Set<string>();

    for (const row of rows) {
      const unit = units.find(
        (item) => item.id === row.unitId,
      );

      if (!unit) {
        continue;
      }

      let baseCode = unit.code
        .trim()
        .toUpperCase();

      if (
        row.parentId &&
        unit.code !== "DOZEN"
      ) {
        baseCode = `${baseCode}-${Number(row.quantity)}`;
      }

      let generatedCode = baseCode;
      let suffix = 2;

      while (usedCodes.has(generatedCode)) {
        generatedCode = `${baseCode}-${suffix}`;
        suffix += 1;
      }

      usedCodes.add(generatedCode);
      codes.set(row.id, generatedCode);
    }

    return codes;
  }

  const packagingCodes =
    generatePackagingCodes();

  function getPackagingLabel(
    row: PackagingRow,
  ): string {
    const unitName = getUnitName(row.unitId);

    if (!row.parentId) {
      return unitName;
    }

    const parent = rows.find(
      (item) => item.id === row.parentId,
    );

    if (!parent) {
      return unitName;
    }

    const parentName = getUnitName(
      parent.unitId,
    );

    const baseQuantity =
      calculateBaseQuantity(row, rows);

    const baseUnitName = getUnitName(
      rows[0].unitId,
    );

    if (baseQuantity === null) {
      return `${unitName} (${row.quantity} ${parentName})`;
    }

    if (parent.id === rows[0].id) {
      return `${unitName} (${row.quantity} ${parentName})`;
    }

    return `${unitName} (${row.quantity} ${parentName} / ${baseQuantity} ${baseUnitName})`;
  }

  function resetForm() {
    setCode("");
    setName("");
    setCategoryId("none");
    setDescription("");
    setError("");

    const pieceUnit = units.find(
      (unit) => unit.code === "PCS",
    );

    setRows([
      {
        ...createPackagingRow(),
        unitId: pieceUnit?.id ?? "",
      },
    ]);

    createProduct.reset();
  }

  function handleOpenChange(
    nextOpen: boolean,
  ) {
    if (createProduct.isPending) {
      return;
    }

    if (nextOpen) {
      resetForm();
    }

    setOpen(nextOpen);
  }

  function updateRow(
    id: string,
    changes: Partial<PackagingRow>,
  ) {
    setRows((previous) =>
      previous.map((row) =>
        row.id === id
          ? { ...row, ...changes }
          : row,
      ),
    );

    setError("");
  }

  function getDozenQuantity(
    parentId: string,
  ): string | null {
    const parent = rows.find(
      (item) => item.id === parentId,
    );

    if (!parent) {
      return null;
    }

    const parentQuantity =
      calculateBaseQuantity(parent, rows);

    if (
      parentQuantity === null ||
      12 % parentQuantity !== 0
    ) {
      return null;
    }

    return String(12 / parentQuantity);
  }

  function selectUnit(
    row: PackagingRow,
    value: string,
  ) {
    const unit = units.find(
      (item) => item.id === value,
    );

    if (!unit) {
      return;
    }

    const changes: Partial<PackagingRow> = {
      unitId: unit.id,
    };

    if (
      unit.code === "DOZEN" &&
      row.parentId
    ) {
      const quantity = getDozenQuantity(
        row.parentId,
      );

      if (quantity !== null) {
        changes.quantity = quantity;
      }
    }

    updateRow(row.id, changes);
  }

  function selectParent(
    row: PackagingRow,
    parentId: string,
  ) {
    const changes: Partial<PackagingRow> = {
      parentId,
    };

    const unit = units.find(
      (item) => item.id === row.unitId,
    );

    if (unit?.code === "DOZEN") {
      const quantity =
        getDozenQuantity(parentId);

      if (quantity !== null) {
        changes.quantity = quantity;
      }
    }

    updateRow(row.id, changes);
  }

  function addPackagingRow() {
    if (rows.length >= MAX_UNITS) {
      return;
    }

    const parent = rows[rows.length - 1];

    setRows((previous) => [
      ...previous,
      createPackagingRow(parent.id),
    ]);

    setError("");
  }

  function removePackagingRow(id: string) {
    if (
      rows.length === 1 ||
      rows[0].id === id
    ) {
      return;
    }

    const hasChildren = rows.some(
      (row) => row.parentId === id,
    );

    if (hasChildren) {
      setError(
        "Remove or reassign the dependent packaging units first.",
      );

      return;
    }

    setRows((previous) =>
      previous.filter((row) => row.id !== id),
    );

    setError("");
  }

  function validateForm(): string | null {
    if (!code.trim()) {
      return "Product code is required.";
    }

    if (code.trim().length > 50) {
      return "Product code must not exceed 50 characters.";
    }

    if (!name.trim()) {
      return "Product name is required.";
    }

    if (name.trim().length > 255) {
      return "Product name must not exceed 255 characters.";
    }

    if (description.trim().length > 5000) {
      return "Description must not exceed 5000 characters.";
    }

    if (
      categoryId !== "none" &&
      !categories.some(
        (category) =>
          category.id === categoryId,
      )
    ) {
      return "Please select a valid category.";
    }

    if (
      rows.length === 0 ||
      rows.length > MAX_UNITS
    ) {
      return "Invalid number of packaging units.";
    }

    if (
      rows.filter((row) => !row.parentId)
        .length !== 1
    ) {
      return "Exactly one base packaging unit is required.";
    }

    if (!rows.some((row) => row.isSellable)) {
      return "At least one packaging unit must be sellable.";
    }

    const configurations = new Set<string>();

    for (const [index, row] of rows.entries()) {
      const label = `Packaging ${index + 1}`;

      const unit = units.find(
        (item) => item.id === row.unitId,
      );

      if (!unit) {
        return `${label}: select a valid unit.`;
      }

      const generatedCode =
        packagingCodes.get(row.id);

      if (
        !generatedCode ||
        generatedCode.length > 50
      ) {
        return `${label}: unable to generate a valid packaging code.`;
      }

      if (!/^[0-9]+$/.test(row.quantity)) {
        return `${label}: quantity must be a positive whole number.`;
      }

      if (
        index > 0 &&
        !rows
          .slice(0, index)
          .some(
            (parent) =>
              parent.id === row.parentId,
          )
      ) {
        return `${label}: select a valid contained unit.`;
      }

      const baseQuantity =
        calculateBaseQuantity(row, rows);

      if (baseQuantity === null) {
        return `${label}: invalid packaging quantity or parent.`;
      }

      if (
        unit.code === "DOZEN" &&
        (
          baseQuantity !== 12 ||
          units.find(
            (item) =>
              item.id === rows[0].unitId,
          )?.code !== "PCS"
        )
      ) {
        return `${label}: one dozen must contain 12 pieces.`;
      }

      const configurationKey = JSON.stringify([
        row.unitId,
        row.parentId,
        Number(row.quantity),
      ]);

      if (
        configurations.has(configurationKey)
      ) {
        return `${label}: this packaging configuration already exists.`;
      }

      configurations.add(configurationKey);

      const price = row.sellingPrice.trim();

      if (row.isSellable && !price) {
        return `${label}: selling price is required.`;
      }

      if (
        price &&
        !/^\d{1,14}(\.\d{1,4})?$/.test(price)
      ) {
        return `${label}: enter a valid non-negative price with up to 4 decimal places.`;
      }
    }

    return null;
  }

  async function handleSubmit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (createProduct.isPending) {
      return;
    }

    setError("");

    const validationError = validateForm();

    if (validationError) {
      setError(validationError);
      return;
    }

    const payload: CatalogItemFullCreate = {
      code: code.trim().toUpperCase(),

      name: name.trim(),

      item_type: "product",

      category_id:
        categoryId === "none"
          ? null
          : categoryId,

      description:
        description.trim() || null,

      units: rows.map((row) => ({
        unit_id: row.unitId,

        packaging_code:
          packagingCodes.get(row.id) ?? "",

        parent_packaging_code: row.parentId
          ? packagingCodes.get(row.parentId) ??
            null
          : null,

        quantity_per_parent: Number(
          row.quantity,
        ),

        selling_price:
          row.sellingPrice.trim() || null,

        is_sellable: row.isSellable,
      })),
    };

    try {
      await createProduct.mutateAsync(payload);

      setOpen(false);
      resetForm();
    } catch (requestError) {
      setError(
        getApiErrorMessage(requestError),
      );
    }
  }

  const referenceDataLoading =
    categoriesQuery.isPending ||
    unitsQuery.isPending;

  const referenceDataError =
    categoriesQuery.isError ||
    unitsQuery.isError;

  return (
    <Dialog
      open={open}
      onOpenChange={handleOpenChange}
    >
      <DialogTrigger>
        <Button className="bg-[#163653] text-white hover:bg-[#20496D]">
          <Plus className="mr-2 h-4 w-4" />
          Add Product
        </Button>
      </DialogTrigger>

      <DialogContent className="max-h-[90dvh] w-[95vw] overflow-y-auto border border-slate-200 bg-white text-slate-900 shadow-2xl sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle className="text-[#163653]">
            Add Product
          </DialogTitle>

          <DialogDescription className="text-slate-500">
            Create a product and configure its
            packaging units and selling prices.
          </DialogDescription>
        </DialogHeader>

        {referenceDataLoading ? (
          <div className="flex items-center justify-center gap-2 py-10 text-sm text-slate-500">
            <Loader2 className="h-5 w-5 animate-spin" />
            Loading categories and units...
          </div>
        ) : referenceDataError ? (
          <div className="space-y-3 py-6">
            <p className="text-sm text-red-600">
              Unable to load categories or units.
            </p>

            <Button
              variant="outline"
              onClick={() => {
                void categoriesQuery.refetch();
                void unitsQuery.refetch();
              }}
            >
              Try again
            </Button>
          </div>
        ) : (
          <form
            onSubmit={handleSubmit}
            className="space-y-6"
          >
            <fieldset
              disabled={createProduct.isPending}
              className="min-w-0 space-y-6"
            >
              <section className="space-y-4">
                <h3 className="text-sm font-semibold text-[#163653]">
                  Product information
                </h3>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-2">
                    <Label htmlFor="product-code">
                      Product code *
                    </Label>

                    <Input
                      id="product-code"
                      className={INPUT_CLASS}
                      value={code}
                      maxLength={50}
                      placeholder="PRD-001"
                      required
                      onChange={(event) =>
                        setCode(
                          event.target.value,
                        )
                      }
                    />
                  </div>

                  <div className="space-y-2">
                    <Label htmlFor="product-name">
                      Product name *
                    </Label>

                    <Input
                      id="product-name"
                      className={INPUT_CLASS}
                      value={name}
                      maxLength={255}
                      placeholder="Enter product name"
                      required
                      onChange={(event) =>
                        setName(
                          event.target.value,
                        )
                      }
                    />
                  </div>
                </div>

                <div className="space-y-2">
                  <Label>Category</Label>

                  <Select
                    value={categoryId}
                    disabled={createProduct.isPending}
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
                      className={
                        SELECT_TRIGGER_CLASS
                      }
                    >
                      <SelectValue placeholder="Select category">
                        {categoryId === "none"
                          ? "Uncategorized"
                          : categories.find(
                              (category) =>
                                category.id ===
                                categoryId,
                            )?.name ??
                            "Select category"}
                      </SelectValue>
                    </SelectTrigger>

                    <SelectContent
                      className={
                        SELECT_CONTENT_CLASS
                      }
                    >
                      <SelectItem value="none">
                        Uncategorized
                      </SelectItem>

                      {categories.map(
                        (category) => (
                          <SelectItem
                            key={category.id}
                            value={category.id}
                          >
                            {category.name}
                          </SelectItem>
                        ),
                      )}
                    </SelectContent>
                  </Select>
                </div>

                <div className="space-y-2">
                  <Label htmlFor="product-description">
                    Description
                  </Label>

                  <textarea
                    id="product-description"
                    value={description}
                    maxLength={5000}
                    rows={3}
                    placeholder="Optional product description"
                    className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                    onChange={(event) =>
                      setDescription(
                        event.target.value,
                      )
                    }
                  />
                </div>
              </section>

              <section className="space-y-4 border-t border-slate-200 pt-5">
                <div>
                  <h3 className="text-sm font-semibold text-[#163653]">
                    Packaging and selling prices
                  </h3>

                  <p className="mt-1 text-sm text-slate-500">
                    Define the base unit first,
                    then add larger packaging
                    units. Each selling price
                    is independent.
                  </p>
                </div>

                <div className="rounded-md border border-teal-200 bg-teal-50 p-3 text-sm text-teal-800">
                  Packaging codes and base
                  quantities are generated
                  automatically.
                </div>

                {rows.map((row, index) => {
                  const isBase = index === 0;

                  const baseQuantity =
                    calculateBaseQuantity(
                      row,
                      rows,
                    );

                  const availableParents =
                    rows.slice(0, index);

                  const selectedParent =
                    rows.find(
                      (parent) =>
                        parent.id ===
                        row.parentId,
                    );

                  const selectedUnit =
                    units.find(
                      (unit) =>
                        unit.id === row.unitId,
                    );

                  const baseUnitName =
                    getUnitName(rows[0].unitId);

                  const generatedCode =
                    packagingCodes.get(row.id);

                  return (
                    <div
                      key={row.id}
                      className="space-y-4 rounded-lg border border-slate-200 bg-slate-50 p-4"
                    >
                      <div className="flex items-center justify-between gap-3">
                        <div>
                          <h4 className="text-sm font-semibold text-[#163653]">
                            {isBase
                              ? "Base unit"
                              : `Packaging ${index + 1}`}
                          </h4>

                          {row.unitId && (
                            <p className="mt-1 text-sm font-medium text-[#268C82]">
                              {baseQuantity ===
                              null
                                ? "Invalid packaging configuration"
                                : `1 ${getUnitName(row.unitId)} = ${baseQuantity.toLocaleString()} ${baseUnitName}`}
                            </p>
                          )}
                        </div>

                        {!isBase && (
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            aria-label={`Remove packaging ${index + 1}`}
                            onClick={() =>
                              removePackagingRow(
                                row.id,
                              )
                            }
                          >
                            <Trash2 className="h-4 w-4 text-red-600" />
                          </Button>
                        )}
                      </div>

                      <div className="grid gap-4 sm:grid-cols-2">
                        <div className="space-y-2">
                          <Label>Unit *</Label>

                          <Select
                            value={row.unitId}
                            disabled={
                              createProduct.isPending
                            }
                            onValueChange={(
                              value,
                            ) => {
                              if (
                                typeof value ===
                                "string"
                              ) {
                                selectUnit(
                                  row,
                                  value,
                                );
                              }
                            }}
                          >
                            <SelectTrigger
                              aria-label={`Unit ${index + 1}`}
                              className={
                                SELECT_TRIGGER_CLASS
                              }
                            >
                              <SelectValue placeholder="Select unit">
                                {getUnitName(
                                  row.unitId,
                                )}
                              </SelectValue>
                            </SelectTrigger>

                            <SelectContent
                              className={
                                SELECT_CONTENT_CLASS
                              }
                            >
                              {units
                                .filter(
                                  (unit) =>
                                    !isBase ||
                                    unit.code !==
                                      "DOZEN",
                                )
                                .map((unit) => (
                                  <SelectItem
                                    key={unit.id}
                                    value={unit.id}
                                  >
                                    {unit.name_th} (
                                    {unit.name_en})
                                  </SelectItem>
                                ))}
                            </SelectContent>
                          </Select>
                        </div>

                        {!isBase && (
                          <div className="space-y-2">
                            <Label>
                              Contains unit *
                            </Label>

                            <Select
                              value={row.parentId}
                              disabled={
                                createProduct.isPending
                              }
                              onValueChange={(
                                value,
                              ) => {
                                if (
                                  typeof value ===
                                  "string"
                                ) {
                                  selectParent(
                                    row,
                                    value,
                                  );
                                }
                              }}
                            >
                              <SelectTrigger
                                aria-label={`Parent unit ${index + 1}`}
                                className={
                                  SELECT_TRIGGER_CLASS
                                }
                              >
                                <SelectValue placeholder="Select parent unit">
                                  {selectedParent
                                    ? getPackagingLabel(
                                        selectedParent,
                                      )
                                    : "Select parent unit"}
                                </SelectValue>
                              </SelectTrigger>

                              <SelectContent
                                className={
                                  SELECT_CONTENT_CLASS
                                }
                              >
                                {availableParents.map(
                                  (parent) => (
                                    <SelectItem
                                      key={
                                        parent.id
                                      }
                                      value={
                                        parent.id
                                      }
                                    >
                                      {getPackagingLabel(
                                        parent,
                                      )}
                                    </SelectItem>
                                  ),
                                )}
                              </SelectContent>
                            </Select>
                          </div>
                        )}

                        {!isBase && (
                          <div className="space-y-2">
                            <Label
                              htmlFor={`quantity-${row.id}`}
                            >
                              Quantity contained *
                            </Label>

                            <Input
                              id={`quantity-${row.id}`}
                              className={
                                INPUT_CLASS
                              }
                              type="number"
                              min={1}
                              max={MAX_QUANTITY}
                              step={1}
                              value={row.quantity}
                              required
                              onChange={(
                                event,
                              ) =>
                                updateRow(
                                  row.id,
                                  {
                                    quantity:
                                      event.target
                                        .value,
                                  },
                                )
                              }
                            />

                            {selectedParent && (
                              <p className="text-xs text-slate-500">
                                Number of{" "}
                                {getUnitName(
                                  selectedParent.unitId,
                                )}{" "}
                                contained in one{" "}
                                {getUnitName(
                                  row.unitId,
                                )}
                                .
                              </p>
                            )}

                            {selectedUnit?.code ===
                              "DOZEN" && (
                              <p className="text-xs text-teal-700">
                                One dozen must
                                contain exactly
                                12 pieces.
                              </p>
                            )}
                          </div>
                        )}

                        <div className="space-y-2">
                          <Label
                            htmlFor={`price-${row.id}`}
                          >
                            Selling price (THB)
                            {row.isSellable
                              ? " *"
                              : ""}
                          </Label>

                          <Input
                            id={`price-${row.id}`}
                            className={
                              INPUT_CLASS
                            }
                            type="text"
                            inputMode="decimal"
                            placeholder="0.00"
                            value={
                              row.sellingPrice
                            }
                            required={
                              row.isSellable
                            }
                            onChange={(
                              event,
                            ) =>
                              updateRow(
                                row.id,
                                {
                                  sellingPrice:
                                    event.target
                                      .value,
                                },
                              )
                            }
                          />
                        </div>
                      </div>

                      <label className="flex cursor-pointer items-center gap-2 text-sm">
                        <input
                          type="checkbox"
                          checked={row.isSellable}
                          className="h-4 w-4 accent-[#163653]"
                          onChange={(event) =>
                            updateRow(row.id, {
                              isSellable:
                                event.target
                                  .checked,
                            })
                          }
                        />

                        Available for sale
                      </label>

                      {row.unitId && (
                        <div className="rounded-md border border-slate-200 bg-white p-3">
                          <p className="text-xs text-slate-500">
                            Automatically calculated
                          </p>

                          <p className="mt-1 text-sm font-medium text-[#163653]">
                            {baseQuantity ===
                            null
                              ? "Invalid quantity"
                              : `1 ${getUnitName(row.unitId)} = ${baseQuantity.toLocaleString()} ${baseUnitName}`}
                          </p>

                          <p className="mt-1 text-xs text-slate-400">
                            Internal packaging code:{" "}
                            {generatedCode ?? "—"}
                          </p>
                        </div>
                      )}
                    </div>
                  );
                })}

                <Button
                  type="button"
                  variant="outline"
                  disabled={
                    rows.length >= MAX_UNITS
                  }
                  className="w-full border-dashed border-slate-300 bg-white text-[#163653] hover:bg-slate-100"
                  onClick={addPackagingRow}
                >
                  <Plus className="mr-2 h-4 w-4" />
                  Add packaging unit
                </Button>
              </section>

              {rows.some(
                (row) => row.unitId,
              ) && (
                <section className="space-y-3 border-t border-slate-200 pt-5">
                  <h3 className="text-sm font-semibold text-[#163653]">
                    Packaging summary
                  </h3>

                  <div className="overflow-x-auto rounded-lg border border-slate-200">
                    <table className="w-full text-left text-sm">
                      <thead className="bg-slate-100 text-slate-600">
                        <tr>
                          <th className="px-3 py-3 font-medium">
                            Unit
                          </th>

                          <th className="px-3 py-3 font-medium">
                            Base quantity
                          </th>

                          <th className="px-3 py-3 text-right font-medium">
                            Price (THB)
                          </th>

                          <th className="px-3 py-3 font-medium">
                            Status
                          </th>
                        </tr>
                      </thead>

                      <tbody>
                        {rows
                          .filter(
                            (row) => row.unitId,
                          )
                          .map((row) => {
                            const quantity =
                              calculateBaseQuantity(
                                row,
                                rows,
                              );

                            return (
                              <tr
                                key={row.id}
                                className="border-t border-slate-200 bg-white"
                              >
                                <td className="px-3 py-3 font-medium">
                                  {getPackagingLabel(
                                    row,
                                  )}
                                </td>

                                <td className="px-3 py-3">
                                  {quantity ===
                                  null
                                    ? "Invalid"
                                    : quantity.toLocaleString()}
                                </td>

                                <td className="px-3 py-3 text-right">
                                  {row.sellingPrice.trim() ||
                                    "—"}
                                </td>

                                <td className="px-3 py-3">
                                  <span
                                    className={
                                      row.isSellable
                                        ? "text-xs font-medium text-emerald-700"
                                        : "text-xs text-slate-500"
                                    }
                                  >
                                    {row.isSellable
                                      ? "Sellable"
                                      : "Not for sale"}
                                  </span>
                                </td>
                              </tr>
                            );
                          })}
                      </tbody>
                    </table>
                  </div>

                  <p className="text-xs text-slate-500">
                    Changing packaging quantities
                    does not automatically change
                    selling prices.
                  </p>
                </section>
              )}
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

            <div className="sticky bottom-0 flex justify-end gap-2 border-t border-slate-200 bg-white py-4">
              <Button
                type="button"
                variant="outline"
                disabled={createProduct.isPending}
                className="border-slate-300 bg-white text-slate-700"
                onClick={() => setOpen(false)}
              >
                Cancel
              </Button>

              <Button
                type="submit"
                disabled={
                  createProduct.isPending ||
                  units.length === 0
                }
                className="bg-[#163653] text-white hover:bg-[#20496D]"
              >
                {createProduct.isPending ? (
                  <>
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                    Saving...
                  </>
                ) : (
                  "Save Product"
                )}
              </Button>
            </div>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}