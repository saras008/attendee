"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Search, ShieldCheck } from "lucide-react";
import { useMemo, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { DataTable, type DataTableColumn } from "@/components/shared/data-table";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { EmployeePicker, OfficePicker, OrganizationPicker } from "@/components/shared/entity-pickers";
import { FormField } from "@/components/shared/form-field";
import { Pagination } from "@/components/shared/pagination";
import { StatusBadge } from "@/components/shared/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Alert, EmptyState } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import type { Paginated, PermissionKey as Permission } from "@/lib/api/types";

export type FieldType = "text" | "number" | "email" | "date" | "time" | "textarea" | "boolean" | "select" | "employee" | "office" | "organization";

export interface ResourceField {
  key: string;
  label: string;
  type?: FieldType;
  required?: boolean;
  placeholder?: string;
  options?: Array<{ value: string; label: string }>;
  defaultValue?: unknown;
  help?: string;
  /** Optional form section label; consecutive fields with the same group render together. */
  group?: string;
}

export interface ResourceColumn {
  key: string;
  header: string;
  cell?: (row: any) => React.ReactNode;
}

interface ResourceManagerProps {
  title: string;
  description?: string;
  endpoint: string;
  queryKey: string;
  fields: ResourceField[];
  columns: ResourceColumn[];
  createPermission: Permission;
  canWrite: (permissions: any, permission: Permission) => boolean;
  searchPlaceholder?: string;
  filters?: Array<{ key: string; label: string; options: Array<{ value: string; label: string }> }>;
  onDelete?: (id: string) => Promise<unknown>;
  deletePermission?: Permission;
  statusEndpoint?: (id: string, status: string) => string;
  extraActions?: (row: any) => React.ReactNode;
  compact?: boolean;
  readOnly?: boolean;
  readOnlyMessage?: string;
  /**
   * Extra notes/warnings shown next to the automatic change diff when editing
   * a record (e.g. "geofence disabled" for attendance policies).
   */
  changeSummary?: (before: any, after: Record<string, unknown>) => string[];
  /** Arbitrary content rendered inside the create/edit dialog (e.g. impact preview). */
  impactPreview?: (values: Record<string, unknown>) => React.ReactNode;
}

function fieldSchema(field: ResourceField): z.ZodTypeAny {
  let schema: z.ZodTypeAny;
  switch (field.type) {
    case "number":
      schema = z.coerce.number();
      break;
    case "boolean":
      schema = z.boolean();
      break;
    default:
      schema = z.string();
  }
  if (field.required) {
    if (field.type === "text" || field.type === "email" || field.type === "date" || field.type === "time" || field.type === "textarea" || !field.type) {
      schema = (schema as z.ZodString).min(1, `${field.label} is required`);
    }
  } else {
    schema = schema.optional();
  }
  return schema;
}

function emptyValues(fields: ResourceField[]): Record<string, unknown> {
  const values: Record<string, unknown> = {};
  for (const field of fields) {
    values[field.key] = field.defaultValue ?? (field.type === "boolean" ? false : "");
  }
  return values;
}

function FormControl({
  field,
  value,
  onChange,
  error,
}: {
  field: ResourceField;
  value: unknown;
  onChange: (value: unknown) => void;
  error?: string;
}) {
  const id = `field-${field.key}`;
  if (field.type === "boolean") {
    return (
      <FormField label={field.label} error={error} hint={field.help}>
        <div className="flex items-center gap-2">
          <Switch id={id} checked={Boolean(value)} onCheckedChange={onChange} />
          <span className="text-sm text-muted-foreground">{value ? "Enabled" : "Disabled"}</span>
        </div>
      </FormField>
    );
  }
  if (field.type === "select") {
    return (
      <FormField label={field.label} htmlFor={id} error={error} required={field.required} hint={field.help}>
        <Select id={id} value={String(value ?? "")} onChange={(event) => onChange(event.target.value)}>
          <option value="">— Select —</option>
          {field.options?.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </Select>
      </FormField>
    );
  }
  if (field.type === "employee" || field.type === "office" || field.type === "organization") {
    const Picker = field.type === "employee" ? EmployeePicker : field.type === "office" ? OfficePicker : OrganizationPicker;
    return (
      <FormField label={field.label} htmlFor={id} error={error} required={field.required} hint={field.help}>
        <Picker value={String(value ?? "")} onChange={(v) => onChange(v)} placeholder={field.placeholder ?? `Select ${field.label.toLowerCase()}`} ariaLabel={field.label} />
      </FormField>
    );
  }
  if (field.type === "textarea") {
    return (
      <FormField label={field.label} htmlFor={id} error={error} required={field.required} hint={field.help}>
        <textarea
          id={id}
          className="flex min-h-20 w-full rounded-md border border-input bg-background px-3 py-2 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          value={String(value ?? "")}
          onChange={(event) => onChange(event.target.value)}
          placeholder={field.placeholder}
        />
      </FormField>
    );
  }
  return (
    <FormField label={field.label} htmlFor={id} error={error} required={field.required} hint={field.help}>
      <Input
        id={id}
        type={field.type ?? "text"}
        value={String(value ?? "")}
        onChange={(event) => onChange(event.target.value)}
        placeholder={field.placeholder}
      />
    </FormField>
  );
}

export function ResourceManager({
  title,
  description,
  endpoint,
  queryKey,
  fields,
  columns,
  createPermission,
  canWrite,
  searchPlaceholder = "Search records",
  filters = [],
  onDelete,
  deletePermission,
  statusEndpoint,
  extraActions,
  compact = false,
  readOnly = false,
  readOnlyMessage,
  changeSummary,
  impactPreview,
}: ResourceManagerProps) {
  const { session } = useSession();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [filterValues, setFilterValues] = useState<Record<string, string>>({});
  const [editing, setEditing] = useState<any | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [deleting, setDeleting] = useState<any | null>(null);
  const [pendingStatusChange, setPendingStatusChange] = useState<{ row: any; status: string } | null>(null);

  const params = useMemo(
    () => ({ page, page_size: 20, search: search || undefined, ...filterValues }),
    [page, search, filterValues],
  );

  const query = useQuery({
    queryKey: [queryKey, params],
    queryFn: () => api.get<Paginated<any>>(endpoint, { params }),
  });

  const schema = useMemo(
    () => z.object(Object.fromEntries(fields.map((field) => [field.key, fieldSchema(field)]))),
    [fields],
  );

  const form = useForm<Record<string, unknown>>({
    resolver: zodResolver(schema) as any,
    defaultValues: emptyValues(fields),
  });

  const saveMutation = useMutation({
    mutationFn: (values: Record<string, unknown>) => {
      const payload = Object.fromEntries(
        Object.entries(values).map(([key, value]) => {
          const field = fields.find((item) => item.key === key);
          if (field?.type === "number") {
            if (value === "" || value === undefined || value === null) return [key, undefined];
            const n = Number(value);
            return [key, Number.isFinite(n) ? n : value];
          }
          if (field?.type === "boolean") return [key, Boolean(value)];
          return [key, value];
        }).filter(([, value]) => value !== "" && value !== undefined),
      );
      return editing
        ? api.patch(`${endpoint}/${editing.id}`, payload)
        : api.post(endpoint, payload);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [queryKey] });
      setDialogOpen(false);
      setEditing(null);
      form.reset(emptyValues(fields));
      toast({ title: editing ? "Record updated" : "Record created", variant: "success" });
    },
    onError: (error) => {
      const msg = error.message || "Save failed";
      // Map backend validation "field: msg" to form errors when possible
      const parts = msg.replace(/^Validation error:\s*/i, "").split(";").map((s) => s.trim()).filter(Boolean);
      let mapped = false;
      for (const part of parts) {
        const idx = part.indexOf(":");
        if (idx > 0) {
          const key = part.slice(0, idx).trim();
          const message = part.slice(idx + 1).trim();
          if (fields.some((f) => f.key === key)) {
            form.setError(key as any, { type: "server", message });
            mapped = true;
          }
        }
      }
      toast({ title: "Save failed", description: msg, variant: "error" });
      if (!mapped) form.clearErrors();
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => (onDelete ? onDelete(id) : api.delete(`${endpoint}/${id}`)),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: [queryKey] });
      setDeleting(null);
      toast({ title: "Record removed", variant: "success" });
    },
    onError: (error) => toast({ title: "Remove failed", description: error.message, variant: "error" }),
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      api.patch(statusEndpoint!(id, status), { status }),
    onSuccess: async (_, vars) => {
      await queryClient.invalidateQueries({ queryKey: [queryKey] });
      setPendingStatusChange(null);
      toast({ title: `Status changed to ${vars.status}`, variant: "success" });
    },
    onError: (error) => toast({ title: "Status update failed", description: error.message, variant: "error" }),
  });

  const writeAllowed = !readOnly && canWrite(session?.permissions, createPermission);
  const canCreate = writeAllowed && Boolean(session?.permissions?.permissions[createPermission]);
  const canDelete = writeAllowed && Boolean(deletePermission && session?.permissions?.permissions[deletePermission]);

  function openCreate() {
    setEditing(null);
    form.reset(emptyValues(fields));
    setDialogOpen(true);
  }

  function openEdit(row: any) {
    setEditing(row);
    const values = emptyValues(fields);
    for (const field of fields) {
      if (row[field.key] !== undefined && row[field.key] !== null) values[field.key] = row[field.key];
    }
    form.reset(values);
    setDialogOpen(true);
  }

  const tableColumns: DataTableColumn<any>[] = useMemo(
    () => [
      ...columns.map((column) => ({
        key: column.key,
        header: column.header,
        cell: column.cell,
      })),
      {
        key: "status",
        header: "Status",
        cell: (row) => <StatusBadge value={row.status ?? row.approval_status} />,
      },
      {
        key: "actions",
        header: "",
        className: "text-right",
        cell: (row) => (
          <div className="flex justify-end gap-1">
            {writeAllowed && statusEndpoint ? (
              <Select
                className="h-8 w-28 text-xs"
                aria-label={`Change status for ${row.name ?? row.id}`}
                value=""
                onChange={(event) => {
                  const value = event.target.value;
                  if (value) setPendingStatusChange({ row, status: value });
                  event.currentTarget.value = "";
                }}
              >
                <option value="">Status…</option>
                <option value="active">Active</option>
                <option value="inactive">Inactive</option>
              </Select>
            ) : null}
            {extraActions?.(row)}
            {writeAllowed ? (
              <Button variant="ghost" size="icon" onClick={() => openEdit(row)} aria-label="Edit record" data-tooltip="Ubah data">
                <Pencil />
              </Button>
            ) : null}
            {canDelete && onDelete ? (
              <Button
                variant="ghost"
                size="icon"
                onClick={() => setDeleting(row)}
                aria-label="Remove record" data-tooltip="Hapus data"
                className="text-destructive"
              >
                ×
              </Button>
            ) : null}
          </div>
        ),
      },
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [columns, writeAllowed, canDelete, statusEndpoint, statusMutation, extraActions],
  );

  const errors = form.formState.errors;
  const watchedValues = useWatch({ control: form.control });

  // Grouped form sections: consecutive fields sharing `group` render together.
  const fieldGroups = useMemo(() => {
    const groups: Array<{ label?: string; fields: ResourceField[] }> = [];
    for (const field of fields) {
      const last = groups[groups.length - 1];
      if (last && last.label === field.group) last.fields.push(field);
      else groups.push({ label: field.group, fields: [field] });
    }
    return groups;
  }, [fields]);

  // Automatic per-field diff shown when editing a record.
  const changeDiff = useMemo(() => {
    if (!editing) return [];
    return fields.flatMap((field) => {
      const before = editing[field.key];
      const after = watchedValues[field.key];
      const normalize = (value: unknown) =>
        value === undefined || value === null || value === "" ? "" : String(value);
      if (normalize(before) === normalize(after)) return [];
      return [{ label: field.label, before: normalize(before) || "—", after: normalize(after) || "—" }];
    });
  }, [editing, fields, watchedValues]);

  const changeNotes =
    editing && changeSummary ? changeSummary(editing, watchedValues as Record<string, unknown>) : [];

  const renderField = (field: ResourceField) => (
    <FormControl
      key={field.key}
      field={field}
      value={watchedValues[field.key]}
      onChange={(value) => form.setValue(field.key, value, { shouldValidate: true })}
      error={errors[field.key]?.message as string | undefined}
    />
  );

  return (
    <div className="space-y-5">
      <div className={compact ? "flex flex-col gap-1 items-end" : "flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"}>
        {compact ? null : (
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
            {description ? <p className="mt-1 text-sm text-muted-foreground">{description}</p> : null}
          </div>
        )}
        {readOnly && readOnlyMessage ? (
          <p className="text-xs text-muted-foreground">{readOnlyMessage}</p>
        ) : null}
        {canCreate ? (
          <Button onClick={openCreate}>
            <Plus /> New {title.replace(/s$/, "")}
          </Button>
        ) : null}
      </div>

      <Card>
        <CardContent className="flex flex-col gap-3 p-4 sm:flex-row">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
              }}
              placeholder={searchPlaceholder}
              className="pl-9"
              aria-label={`Search ${title}`}
            />
          </div>
          {filters.map((filter) => (
            <Select
              key={filter.key}
              aria-label={filter.label}
              className="sm:w-48"
              value={filterValues[filter.key] ?? ""}
              onChange={(event) => {
                setFilterValues((current) => ({ ...current, [filter.key]: event.target.value }));
                setPage(1);
              }}
            >
              <option value="">{filter.label}: all</option>
              {filter.options.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </Select>
          ))}
        </CardContent>
      </Card>

      {query.isError ? (
        <Alert variant="destructive">
          <div className="space-y-2">
            <p>{(query.error as Error).message}</p>
            <Button size="sm" variant="outline" onClick={() => query.refetch()}>Retry</Button>
          </div>
        </Alert>
      ) : null}

      <Card className="overflow-hidden">
        {query.isPending ? (
          <DataTable data={[]} columns={tableColumns} isLoading />
        ) : query.data?.items?.length ? (
          <>
            <DataTable data={query.data.items} columns={tableColumns} />
            <Pagination result={query.data} page={page} onPageChange={setPage} />
          </>
        ) : (
          <EmptyState title={`No ${title.toLowerCase()} found`} description="Try a different search or create a new record." />
        )}
      </Card>

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editing ? `Edit ${title.replace(/s$/, "")}` : `Create ${title.replace(/s$/, "")}`}</DialogTitle>
            <DialogDescription>
              Changes are sent to the FastAPI backend, which validates all business rules.
            </DialogDescription>
          </DialogHeader>
          <form
            className="grid gap-4 sm:grid-cols-2"
            onSubmit={form.handleSubmit((values) => saveMutation.mutate(values))}
          >
            {fieldGroups.map((group, index) =>
              group.label ? (
                <div key={group.label} className="space-y-4 sm:col-span-2 rounded-md border p-3">
                  <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    {group.label}
                  </p>
                  <div className="grid gap-4 sm:grid-cols-2">{group.fields.map(renderField)}</div>
                </div>
              ) : (
                <div key={`ungrouped-${index}`} className="contents">
                  {group.fields.map(renderField)}
                </div>
              ),
            )}
            {editing && (changeDiff.length > 0 || changeNotes.length > 0) ? (
              <div className="space-y-2 sm:col-span-2 rounded-md border border-warning/40 bg-warning/5 p-3">
                <p className="text-sm font-medium">Konfirmasi perubahan</p>
                {changeDiff.length > 0 ? (
                  <ul className="space-y-1 text-sm text-muted-foreground">
                    {changeDiff.map((row) => (
                      <li key={row.label}>
                        {row.label}: <span className="line-through">{row.before}</span>{" "}
                        <span aria-hidden>→</span>{" "}
                        <span className="font-medium text-foreground">{row.after}</span>
                      </li>
                    ))}
                  </ul>
                ) : null}
                {changeNotes.map((note) => (
                  <p key={note} className="text-sm text-warning">{note}</p>
                ))}
              </div>
            ) : null}
            {impactPreview ? (
              <div className="sm:col-span-2">{impactPreview(watchedValues as Record<string, unknown>)}</div>
            ) : null}
            <DialogFooter className="sm:col-span-2">
              <Button type="button" variant="outline" onClick={() => setDialogOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={saveMutation.isPending}>
                {saveMutation.isPending ? "Saving…" : "Save"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={Boolean(deleting)}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={`Remove ${title.replace(/s$/, "")}?`}
        description="This action is irreversible and may be rejected by the backend if the record is in use."
        confirmLabel="Remove"
        destructive
        pending={deleteMutation.isPending}
        onConfirm={() => deleting && deleteMutation.mutate(String(deleting.id))}
      />
      <ConfirmDialog
        open={Boolean(pendingStatusChange)}
        onOpenChange={(open) => !open && setPendingStatusChange(null)}
        title={`Change status to ${pendingStatusChange?.status ?? ""}?`}
        description="This updates the record status through the backend and may affect related workflows."
        confirmLabel="Change status"
        destructive={pendingStatusChange?.status === "inactive"}
        pending={statusMutation.isPending}
        onConfirm={() =>
          pendingStatusChange &&
          statusMutation.mutate({ id: String(pendingStatusChange.row.id), status: pendingStatusChange.status })
        }
      >
        {pendingStatusChange ? (
          <p className="text-sm text-muted-foreground">
            Record: <span className="font-medium text-foreground">{pendingStatusChange.row.name ?? pendingStatusChange.row.id}</span>
          </p>
        ) : null}
      </ConfirmDialog>

      {!canCreate && !writeAllowed ? (
        <p className="flex items-center gap-2 text-xs text-muted-foreground">
          <ShieldCheck className="size-4" />
          {readOnly && readOnlyMessage
            ? readOnlyMessage
            : "Read-only access: your role does not grant write permissions."}
        </p>
      ) : null}
    </div>
  );
}

export function statusColumn(): ResourceColumn {
  return { key: "status", header: "Status", cell: (row) => <StatusBadge value={row.status} /> };
}
