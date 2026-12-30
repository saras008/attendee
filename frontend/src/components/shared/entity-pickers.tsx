"use client";

import { EntitySelect, type EntityOption } from "@/components/shared/entity-select";
import { endpoints } from "@/lib/api/endpoints";

interface PickerProps {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  ariaLabel?: string;
  valueLabel?: string | null;
  disabled?: boolean;
  allowClear?: boolean;
  className?: string;
  params?: Record<string, unknown>;
}

export function EmployeePicker({ ariaLabel = "Employee", placeholder = "Select employee…", params, ...props }: PickerProps & { params?: Record<string, unknown> }) {
  return (
    <EntitySelect
      {...props}
      params={params}
      ariaLabel={ariaLabel}
      placeholder={placeholder}
      searchPlaceholder="Search by name, number, or email"
      endpoint={endpoints.employees.list}
      mapItem={(e: any): EntityOption => ({
        value: e.id,
        label: e.full_name ?? e.employee_number ?? e.id,
        description: [e.employee_number, e.email].filter(Boolean).join(" · "),
        keywords: `${e.employee_number ?? ""} ${e.email ?? ""}`,
      })}
    />
  );
}

export function OfficePicker({ ariaLabel = "Office", placeholder = "Select office…", params, ...props }: PickerProps & { params?: Record<string, unknown> }) {
  return (
    <EntitySelect
      {...props}
      ariaLabel={ariaLabel}
      placeholder={placeholder}
      searchPlaceholder="Search offices"
      params={params}
      endpoint={endpoints.offices.list}
      mapItem={(o: any): EntityOption => ({
        value: o.id,
        label: o.name ?? o.code ?? o.id,
        description: [o.code, o.address].filter(Boolean).join(" · "),
        keywords: o.code ?? "",
      })}
    />
  );
}

export function OrganizationPicker({ ariaLabel = "Organization", placeholder = "All organizations", ...props }: PickerProps) {
  return (
    <EntitySelect
      {...props}
      ariaLabel={ariaLabel}
      placeholder={placeholder}
      searchPlaceholder="Search organizations"
      endpoint={endpoints.organizations.list}
      mapItem={(o: any): EntityOption => ({
        value: o.id,
        label: o.name ?? o.code ?? o.id,
        description: o.code,
        keywords: o.code ?? "",
      })}
    />
  );
}

export function DepartmentPicker({ ariaLabel = "Department", placeholder = "Select department…", params, ...props }: PickerProps) {
  return (
    <EntitySelect
      {...props}
      ariaLabel={ariaLabel}
      placeholder={placeholder}
      params={{ status: "active", ...params }}
      searchPlaceholder="Search departments"
      endpoint={endpoints.departments.list}
      mapItem={(d: any): EntityOption => ({
        value: d.id,
        label: d.name ?? d.code ?? d.id,
        description: d.code,
        keywords: d.code ?? "",
      })}
    />
  );
}

export function PositionPicker({ ariaLabel = "Position", placeholder = "Select position…", params, ...props }: PickerProps) {
  return (
    <EntitySelect
      {...props}
      ariaLabel={ariaLabel}
      placeholder={placeholder}
      params={{ status: "active", ...params }}
      searchPlaceholder="Search positions"
      endpoint={endpoints.positions.list}
      mapItem={(p: any): EntityOption => ({
        value: p.id,
        label: p.name ?? p.code ?? p.id,
        description: p.code,
        keywords: p.code ?? "",
      })}
    />
  );
}
