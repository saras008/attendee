"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, KeyRound, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { DepartmentPicker, EmployeePicker, OfficePicker, PositionPicker } from "@/components/shared/entity-pickers";
import { FormField } from "@/components/shared/form-field";
import { StatusBadge } from "@/components/shared/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, EmptyState, LoadingBlock } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/hooks/use-session";
import { api, ApiError } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { Employee, EmployeeOffice, RoleItem, Paginated, Shift } from "@/lib/api/types";
import { ROLE_LABELS } from "@/lib/auth/permissions";
import { QualificationPanel } from "@/components/employees/qualification-panel";
import { EmploymentReview } from "@/components/employees/employment-review";
import { PlacementHistory } from "@/components/employees/placement-history";
import { employmentLabels, readinessLabels, saveIdentity } from "@/components/employees/identity";
import { formatDate } from "@/lib/utils";

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

const profileSchema = z.object({
  employee_number: z.string().min(1, "Employee number is required"),
  full_name: z.string().min(1, "Full name is required"),
  email: z.string().email("Valid email required").optional().or(z.literal("")),
  phone: z.string().optional(),
  department_id: z.string().optional(),
  position_id: z.string().optional(),
  manager_id: z.string().optional(),
  service_line: z.enum(["security", "cleaning", "manpower", "driver"]),
  hire_date: z.string().optional(),
  employment_status: z.string().min(1),
});

const accountSchema = z.object({
  email: z.string().email("Valid email required"),
  password: z.string().min(12, "At least 12 characters"),
});

const loginEmailSchema = z.object({
  email: z.string().trim().email("Masukkan alamat email yang valid.").max(255),
});

type ProfileValues = z.infer<typeof profileSchema>;
type AccountValues = z.infer<typeof accountSchema>;
type EmployeeAccount = {
  user_id: string;
  email: string;
  is_active: boolean;
  roles: Array<{ id: string; name: string; organization_id: string | null; office_id: string | null }>;
};

type PendingAction = {
  title: string;
  description: string;
  confirmLabel: string;
  destructive?: boolean;
  run: () => Promise<unknown>;
};

export default function EmployeeDetailPage() {
  const { id } = useParams<{ id: string }>();
  const employeeId = Array.isArray(id) ? id[0] : id;
  const isValidEmployeeId = UUID_RE.test(employeeId ?? "");
  const { session, can } = useSession();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [newRoleId, setNewRoleId] = useState("");
  const [roleOfficeId, setRoleOfficeId] = useState("");
  const [officeId, setOfficeId] = useState("");
  const [makePrimary, setMakePrimary] = useState(false);
  const [tempPassword, setTempPassword] = useState<string | null>(null);
  const [pendingAction, setPendingAction] = useState<PendingAction | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [editingLoginEmail, setEditingLoginEmail] = useState(false);

  const isSuperAdmin = Boolean(session?.permissions.is_super_admin);
  const isHrAdmin = !isSuperAdmin && Boolean(session?.permissions.roles.includes("hr_admin"));
  const readAllowed = can("employees.read");
  const canWrite = can("employees.write") && !isSuperAdmin;
  const canManageAccount = can("accounts.manage") && !isSuperAdmin;
  const canReadRoles = can("roles.read");
  const canReadAttendance = false; // attendance module removed
  const searchParams = useSearchParams();
  const [tab, setTab] = useState(() =>
    searchParams.get("tab") === "assignments" ? "assignments"
      : searchParams.get("tab") === "account" && canManageAccount ? "account" : "profile",
  );
  const accessScopeKey = JSON.stringify({
    userId: session?.permissions.user_id,
    roles: session?.permissions.roles.slice().sort(),
    organizationIds: session?.permissions.organization_ids.slice().sort(),
    officeIds: session?.permissions.office_ids.slice().sort(),
    employeeId: session?.permissions.employee_id,
  });

  const employeeQuery = useQuery({
    queryKey: ["employee", employeeId, accessScopeKey],
    queryFn: () => api.get<Employee>(endpoints.employees.detail(employeeId)),
    enabled: isValidEmployeeId && readAllowed,
  });

  const officesQuery = useQuery({
    queryKey: ["employee-offices", employeeId, accessScopeKey],
    queryFn: () => api.get<EmployeeOffice[]>(endpoints.employees.offices(employeeId)),
    enabled: isValidEmployeeId && readAllowed,
  });

  const accountQuery = useQuery({
    queryKey: ["employee-account", employeeId, accessScopeKey],
    queryFn: () => api.get<EmployeeAccount>(endpoints.employees.account(employeeId)),
    enabled: isValidEmployeeId && Boolean(canManageAccount),
    retry: false,
  });

  const rolesQuery = useQuery({
    queryKey: ["roles-all", accessScopeKey],
    queryFn: () => api.get<RoleItem[]>(endpoints.admin.roles),
    enabled: Boolean(canManageAccount && canReadRoles),
  });

  const profileForm = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    values: employeeQuery.data
      ? {
          employee_number: employeeQuery.data.employee_number,
          full_name: employeeQuery.data.full_name,
          email: employeeQuery.data.email ?? "",
          phone: employeeQuery.data.phone ?? "",
          department_id: employeeQuery.data.department_id ?? "",
          position_id: employeeQuery.data.position_id ?? "",
          manager_id: employeeQuery.data.manager_id ?? "",
          service_line: employeeQuery.data.service_line,
          hire_date: employeeQuery.data.hire_date ?? "",
          employment_status: employeeQuery.data.employment_status ?? "active",
        }
      : undefined,
  });
  const watchedDepartmentId = useWatch({ control: profileForm.control, name: "department_id" }) ?? "";
  const watchedPositionId = useWatch({ control: profileForm.control, name: "position_id" }) ?? "";
  const watchedManagerId = useWatch({ control: profileForm.control, name: "manager_id" }) ?? "";

  const accountForm = useForm<AccountValues>({
    resolver: zodResolver(accountSchema),
    defaultValues: { email: "", password: "" },
  });
  const loginEmailForm = useForm<z.infer<typeof loginEmailSchema>>({
    resolver: zodResolver(loginEmailSchema),
    defaultValues: { email: "" },
  });

  async function runPendingAction() {
    if (!pendingAction) return;
    try {
      setConfirming(true);
      await pendingAction.run();
      setPendingAction(null);
    } finally {
      setConfirming(false);
    }
  }

  const updateMutation = useMutation({
    mutationFn: (values: ProfileValues) => {
      const payload: Record<string, string | null | undefined> = {
        expected_updated_at: employeeQuery.data?.updated_at,
        full_name: values.full_name,
        department_id: values.department_id || null,
        position_id: values.position_id || null,
        ...(profileForm.getFieldState("hire_date").isDirty ? { hire_date: values.hire_date || null } : {}),
        ...(profileForm.getFieldState("employment_status").isDirty ? { employment_status: values.employment_status } : {}),
      };
      if (profileForm.getFieldState("service_line").isDirty) {
        payload.service_line = values.service_line;
      }
      if (isHrAdmin && profileForm.getFieldState("manager_id").isDirty) {
        payload.manager_id = values.manager_id || null;
      }
      if (isHrAdmin) {
        payload.email = values.email || null;
        payload.phone = values.phone || null;
      }
      return saveIdentity(reviewed => api.patch(endpoints.employees.detail(employeeId), { ...payload, identity_reviewed: reviewed }));
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["employment", employeeId] });
      await queryClient.invalidateQueries({ queryKey: ["employee", employeeId] });
      await queryClient.invalidateQueries({ queryKey: ["employees"] });
      await queryClient.invalidateQueries({ queryKey: ["employee-account", employeeId] });
      toast({ title: "Employee updated", variant: "success" });
    },
    onError: (error) => toast({ title: "Could not update employee", description: (error as Error).message, variant: "error" }),
  });

  const assignOfficeMutation = useMutation({
    mutationFn: (payload: { office_id: string; is_primary: boolean }) =>
      api.post(endpoints.employees.offices(employeeId), payload),
    onSuccess: async () => {
      setOfficeId("");
      setMakePrimary(false);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["employment", employeeId] }),
        queryClient.invalidateQueries({ queryKey: ["placements", employeeId] }),
        queryClient.invalidateQueries({ queryKey: ["employee-offices", employeeId] }),
        queryClient.invalidateQueries({ queryKey: ["employee", employeeId] }),
        queryClient.invalidateQueries({ queryKey: ["employees"] }),
      ]);
      toast({ title: "Penempatan lokasi disimpan", variant: "success" });
    },
    onError: (error) => toast({ title: "Lokasi gagal disimpan", description: (error as Error).message, variant: "error" }),
  });

  const removeOfficeMutation = useMutation({
    mutationFn: (office_id: string) => api.delete(`employees/${employeeId}/offices/${office_id}`),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["employment", employeeId] }),
        queryClient.invalidateQueries({ queryKey: ["placements", employeeId] }),
        queryClient.invalidateQueries({ queryKey: ["employee-offices", employeeId] }),
        queryClient.invalidateQueries({ queryKey: ["employee", employeeId] }),
        queryClient.invalidateQueries({ queryKey: ["employees"] }),
      ]);
      toast({ title: "Lokasi dihapus", variant: "success" });
    },
    onError: (error) => toast({ title: "Could not remove office", description: (error as Error).message, variant: "error" }),
  });

  const createAccountMutation = useMutation({
    mutationFn: (values: AccountValues) => api.post(endpoints.employees.account(employeeId), values),
    onSuccess: async (data: any) => {
      setTempPassword(data.temporary_password ?? null);
      accountForm.reset();
      await queryClient.invalidateQueries({ queryKey: ["employee-account", employeeId] });
      await queryClient.invalidateQueries({ queryKey: ["employment", employeeId] });
      await queryClient.invalidateQueries({ queryKey: ["employee", employeeId] });
      await queryClient.invalidateQueries({ queryKey: ["employees"] });
      toast({ title: "Account created", variant: "success" });
    },
    onError: (error) => toast({ title: "Could not create account", description: (error as Error).message, variant: "error" }),
  });

  const loginEmailMutation = useMutation({
    mutationFn: (email: string) => api.patch<EmployeeAccount>(endpoints.employees.accountEmail(employeeId), { email }),
    onSuccess: async (updated) => {
      queryClient.setQueryData(["employee-account", employeeId, accessScopeKey], updated);
      await queryClient.invalidateQueries({ queryKey: ["employee-account", employeeId] });
      setEditingLoginEmail(false);
      toast({ title: "Email login diperbarui", variant: "success" });
    },
    onError: (error) => toast({
      title: "Email login gagal diperbarui",
      description: error instanceof ApiError && error.status === 409
        ? "Email ini sudah digunakan oleh akun lain."
        : (error as Error).message,
      variant: "error",
    }),
  });

  const accountStatusMutation = useMutation({
    mutationFn: (is_active: boolean) => api.patch(`${endpoints.employees.account(employeeId)}/status`, { is_active }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["employee-account", employeeId] });
      await queryClient.invalidateQueries({ queryKey: ["employment", employeeId] });
      await queryClient.invalidateQueries({ queryKey: ["employee", employeeId] });
      await queryClient.invalidateQueries({ queryKey: ["employees"] });
      toast({ title: "Account status updated", variant: "success" });
    },
    onError: (error) => toast({ title: "Could not update account", description: (error as Error).message, variant: "error" }),
  });

  const resetPasswordMutation = useMutation({
    mutationFn: () => api.post(endpoints.employees.resetPassword(employeeId)),
    onSuccess: (data: any) => {
      setTempPassword(data.temporary_password ?? null);
      toast({ title: "Password reset", variant: "success" });
    },
    onError: (error) => toast({ title: "Could not reset password", description: (error as Error).message, variant: "error" }),
  });

  const addRoleMutation = useMutation({
    mutationFn: (grant: { name: string; organization_id: string; office_id?: string }) =>
      api.post(`${endpoints.employees.account(employeeId)}/roles`, grant),
    onSuccess: async () => {
      setNewRoleId("");
      setRoleOfficeId("");
      await queryClient.invalidateQueries({ queryKey: ["employee-account", employeeId] });
      await queryClient.invalidateQueries({ queryKey: ["employment", employeeId] });
      toast({ title: "Role added", variant: "success" });
    },
    onError: (error) => toast({ title: "Could not add role", description: (error as Error).message, variant: "error" }),
  });

  const removeRoleMutation = useMutation({
    mutationFn: (userRoleId: string) => api.delete(`employees/${employeeId}/account/roles/${userRoleId}`),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["employee-account", employeeId] });
      await queryClient.invalidateQueries({ queryKey: ["employment", employeeId] });
      toast({ title: "Role removed", variant: "success" });
    },
    onError: (error) => toast({ title: "Could not remove role", description: (error as Error).message, variant: "error" }),
  });

  const account = accountQuery.data;
  const employee = employeeQuery.data;
  const availableRoles = (rolesQuery.data ?? []).filter((role) =>
    role.name !== "super_admin" && (
      role.scope === "Lokasi" || !account?.roles.some((grant) =>
        grant.name === role.name && grant.organization_id === employee?.organization_id && !grant.office_id,
      )
    ),
  );
  const grantLabels = (account?.roles ?? []).map(grant => ({
    id: grant.id, label: (ROLE_LABELS[grant.name] ?? grant.name) + (grant.office_id
      ? " · " + (officesQuery.data?.find(o => o.office_id === grant.office_id)?.office_name ?? "Lokasi khusus") : ""),
  }));
  const currentAccess = grantLabels.map(g => g.label).join(", ") || "Tanpa peran";
  const selectedRole = availableRoles.find((role) => role.id === newRoleId);
  const requiresRoleOffice = selectedRole?.scope === "Lokasi";
  const roleOffices = (officesQuery.data ?? []).filter((office) => !account?.roles.some((grant) =>
    grant.name === selectedRole?.name && grant.office_id === office.office_id,
  ));

  if (!isValidEmployeeId) {
    return (
      <div className="space-y-4 animate-fade-in">
        <Alert variant="destructive">
          <div className="space-y-3">
            <p>Invalid employee ID. Open this page from the employee directory.</p>
            <Button asChild variant="outline" size="sm"><Link href="/employees">Back to employees</Link></Button>
          </div>
        </Alert>
      </div>
    );
  }

  if (!readAllowed) {
    return (
      <div className="space-y-4 animate-fade-in">
        <EmptyState
          title="Employee profile is not available"
          description="Client users can monitor contracted service coverage from the Client Portal; individual employee profiles are private."
        />
      </div>
    );
  }

  if (employeeQuery.isError) {
    return (
      <div className="space-y-4 animate-fade-in">
        <Alert variant="destructive">
          <div className="space-y-3">
            <p>{(employeeQuery.error as Error).message}</p>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" onClick={() => employeeQuery.refetch()}>Retry</Button>
              <Button asChild size="sm" variant="ghost"><Link href="/employees">Back to employees</Link></Button>
            </div>
          </div>
        </Alert>
      </div>
    );
  }

  if (employeeQuery.isPending || !employee) return <LoadingBlock label="Loading employee…" />;

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          <Button asChild variant="ghost" size="icon" aria-label="Back to employees" data-tooltip="Kembali ke daftar karyawan">
            <Link href="/employees"><ArrowLeft /></Link>
          </Button>
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">{employee.full_name}</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              {employee.employee_number}
              {employee.email ? ` · ${employee.email}` : ""}
              {employee.phone ? ` · ${employee.phone}` : ""}
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
              <span>Profil</span><StatusBadge value={employee.status} />
              <span>Hubungan kerja · {employmentLabels[employee.employment_status ?? ""] ?? "Belum tercatat"}</span>
              {employee.account_status && <span>Akun · {({ active: "Aktif", inactive: "Nonaktif", unlinked: "Belum terhubung" })[employee.account_status]}</span>}
              {employee.readiness && <span>Kesiapan · {readinessLabels[employee.readiness]}</span>}
              <span className="rounded-full bg-muted px-2 py-1 text-xs text-muted-foreground">Hired {formatDate(employee.hire_date)}</span>
              {employee.department_name ? <span className="rounded-full bg-muted px-2 py-1 text-xs text-muted-foreground">{employee.department_name}</span> : null}
              {employee.position_name ? <span className="rounded-full bg-muted px-2 py-1 text-xs text-muted-foreground">{employee.position_name}</span> : null}
              {isSuperAdmin && employee.organization_name ? (
                <span className="rounded-full bg-muted px-2 py-1 text-xs text-muted-foreground">
                  {employee.organization_name} · primary service: {employee.organization_service_type ?? "not configured"}
                </span>
              ) : null}
            </div>
          </div>
        </div>
        <Button asChild variant="outline"><Link href="/employees">Employee directory</Link></Button>
      </div>

      {tempPassword ? (
        <Alert variant="warning"><p className="mb-2 font-medium">Temporary password — copy now</p>
          <div className="flex flex-wrap items-center gap-2">
            <code className="rounded bg-amber-100 px-2 py-1 text-sm dark:bg-amber-900/30">{tempPassword}</code>
            <Button size="sm" variant="outline" onClick={() => navigator.clipboard.writeText(tempPassword)}>Copy</Button>
            <Button size="sm" variant="ghost" onClick={() => setTempPassword(null)}>Dismiss</Button>
          </div>
        </Alert>
      ) : null}

      {isSuperAdmin ? (
        <Alert variant="info">
          Cross-organization view is limited to names and operational information. Contact details and sensitive profile data are hidden.
        </Alert>
      ) : null}

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="profile">Profile</TabsTrigger>
          {isHrAdmin && <TabsTrigger value="employment">Riwayat kerja</TabsTrigger>}
          <TabsTrigger value="assignments">Penugasan</TabsTrigger>
          {canManageAccount ? <TabsTrigger value="account">Account & roles</TabsTrigger> : null}
          {canReadAttendance ? <TabsTrigger value="attendance">Attendance history</TabsTrigger> : null}
        </TabsList>

        {isHrAdmin && <TabsContent value="employment">
          <Card><CardHeader><CardTitle>Riwayat hubungan kerja</CardTitle>
            <CardDescription>Urutan terbaru dahulu. Data awal menunjukkan status saat migrasi.</CardDescription></CardHeader>
            <CardContent>
              {!employee.employment_history?.length && <p>Belum ada riwayat tercatat.</p>}
              {employee.employment_history?.map((entry, index) => <div className="border-t py-3" key={index}>
                <p className="font-medium">Periode {entry.period} · {employmentLabels[entry.employment_status]}</p>
                <p className="text-sm text-muted-foreground">{entry.source === "baseline" ? "Data awal" : "Berlaku"} · {new Date(entry.effective_at).toLocaleString("id-ID")}
                  {entry.hire_date && " · Mulai kerja " + formatDate(entry.hire_date)}</p>
              </div>)}
            </CardContent>
          </Card>
        </TabsContent>}
        <TabsContent value="profile">
          <Card>
            <CardHeader>
              <CardTitle>Profile</CardTitle>
              <CardDescription>Edit employee identity and employment details. Changes are validated and audited by the backend.</CardDescription>
            </CardHeader>
            <CardContent>
              <form className="grid gap-4 sm:grid-cols-2" onSubmit={profileForm.handleSubmit((values) => updateMutation.mutate(values))}>
                <FormField label="Employee number" htmlFor="employee_number" error={profileForm.formState.errors.employee_number?.message} required>
                  <Input id="employee_number" readOnly {...profileForm.register("employee_number")} />
                </FormField>
                <FormField label="Full name" htmlFor="full_name" error={profileForm.formState.errors.full_name?.message} required>
                  <Input id="full_name" disabled={!canWrite} {...profileForm.register("full_name")} />
                </FormField>
                <FormField label="Email kontak" htmlFor="email" hint="Email login dikelola di tab Akun dan Hak Akses." error={profileForm.formState.errors.email?.message}>
                  <Input id="email" type="email" disabled={!canWrite || !isHrAdmin} {...profileForm.register("email")} />
                </FormField>
                <FormField label="Phone" htmlFor="phone">
                  <Input id="phone" disabled={!canWrite || !isHrAdmin} {...profileForm.register("phone")} />
                </FormField>
                <FormField label="Department" htmlFor="department_id" hint={employee.department_name ? `Current: ${employee.department_name}` : "Optional"}>
                  <DepartmentPicker value={watchedDepartmentId} valueLabel={employee.department_name} onChange={(v) => profileForm.setValue("department_id", v, { shouldDirty: true })} ariaLabel="Department" placeholder="Select department" disabled={!canWrite} />
                </FormField>
                <FormField label="Position" htmlFor="position_id" hint={employee.position_name ? `Current: ${employee.position_name}` : "Optional"}>
                  <PositionPicker value={watchedPositionId} valueLabel={employee.position_name} onChange={(v) => profileForm.setValue("position_id", v, { shouldDirty: true })} ariaLabel="Position" placeholder="Select position" disabled={!canWrite} />
                </FormField>
                <FormField label="Lini layanan" htmlFor="service_line" hint="Menentukan menu kerja di aplikasi mobile." required>
                  <Select id="service_line" disabled={!canWrite || employeeQuery.data?.service_line === "driver"} {...profileForm.register("service_line")}>
                    <option value="security">Sekuriti</option>
                    <option value="cleaning">Cleaning</option>
                    <option value="manpower">Manpower</option>
                    <option value="driver" disabled>Driver</option>
                  </Select>
                </FormField>
                {isHrAdmin ? (
                  <FormField label="Atasan langsung" htmlFor="manager_id" hint="Pilih atasan tetap dengan peran pengawas. Atur pengganti sementara di Penugasan. Perubahan jabatan tidak menambah hak akses.">
                    <EmployeePicker
                      value={watchedManagerId}
                      onChange={(value) => profileForm.setValue("manager_id", value, { shouldDirty: true })}
                      ariaLabel="Atasan langsung"
                      placeholder="Pilih atasan langsung"
                      params={{ organization_id: employee.organization_id }}
                      disabled={!canWrite}
                      allowClear
                    />
                  </FormField>
                ) : null}
                <FormField label="Hire date" htmlFor="hire_date">
                  <Input id="hire_date" type="date" disabled={!canWrite} {...profileForm.register("hire_date")} />
                </FormField>
                <FormField label="Status hubungan kerja" htmlFor="employment_status" hint="Perubahan berlaku saat disimpan. Draf, penangguhan, berhenti dan arsip menonaktifkan akses. Akun tidak otomatis aktif kembali.">
                  <Select id="employment_status" disabled={!canWrite} {...profileForm.register("employment_status")}>
                    {Object.entries(employmentLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                  </Select>
                </FormField>
                {canWrite ? (
                  <div className="sm:col-span-2 flex items-center gap-3">
                    <Button type="submit" disabled={updateMutation.isPending}>Save changes</Button>
                    {updateMutation.isPending ? <span className="text-sm text-muted-foreground">Saving…</span> : null}
                  </div>
                ) : <p className="sm:col-span-2 text-sm text-muted-foreground">You have read-only access to this profile.</p>}
              </form>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="assignments">
          {isHrAdmin && canWrite && <EmploymentReview key={employeeId + accessScopeKey} employee={employee} scope={accessScopeKey} />}
          {isHrAdmin && canWrite && <QualificationPanel key={employeeId + accessScopeKey + employee.service_line} employeeId={employeeId} scope={accessScopeKey} />}
          {isHrAdmin && canWrite && employee.service_line !== "driver" && (
            <PlacementHistory key={employeeId} employee={employee} scope={accessScopeKey} />
          )}
          <Card>
            <CardHeader>
              <CardTitle>Lokasi kerja</CardTitle>
              <CardDescription>Tambahkan lokasi kerja karyawan dan pilih satu sebagai lokasi utama.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {canWrite ? (
                <form
                  className="space-y-3"
                  onSubmit={(event) => {
                    event.preventDefault();
                    if (officeId) assignOfficeMutation.mutate({
                      office_id: officeId,
                      is_primary: makePrimary || Boolean(officesQuery.data?.find((item) => item.office_id === officeId)?.is_primary),
                    });
                  }}
                >
                  <div className="flex flex-col gap-2 sm:flex-row">
                    <div className="flex-1">
                      <OfficePicker value={officeId} onChange={setOfficeId} params={{ organization_id: employee.organization_id }}
                        placeholder="Pilih lokasi kerja" ariaLabel="Pilih lokasi kerja" />
                    </div>
                    <Button type="submit" variant="secondary" disabled={!officeId || officesQuery.isPending || officesQuery.isError || assignOfficeMutation.isPending || removeOfficeMutation.isPending}>
                      <Plus /> Simpan penempatan
                    </Button>
                  </div>
                  <label className="flex items-center gap-2 text-sm">
                    <input type="checkbox" checked={makePrimary} onChange={(event) => setMakePrimary(event.target.checked)} />
                    Jadikan lokasi utama
                  </label>
                </form>
              ) : null}
              <div className="space-y-2">
                {officesQuery.isPending ? <LoadingBlock label="Memuat lokasi kerja…" /> : officesQuery.isError ? (
                  <Alert variant="destructive">Lokasi kerja gagal dimuat. <Button variant="link" onClick={() => void officesQuery.refetch()}>Coba lagi</Button></Alert>
                ) : officesQuery.data?.length ? (
                  officesQuery.data.map((office) => (
                    <div key={office.office_id} className="flex items-center justify-between gap-3 rounded-md border px-3 py-2">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium">{office.office_name ?? "Lokasi kerja"}</p>
                        <p className="truncate text-xs text-muted-foreground">{office.office_code ?? "—"}</p>
                        {office.is_primary && <span className="text-xs font-semibold text-blue-700">Lokasi utama</span>}
                      </div>
                      {canWrite ? (
                        <div className="flex flex-wrap items-center justify-end gap-1">
                          {!office.is_primary && <Button size="sm" variant="outline"
                            disabled={assignOfficeMutation.isPending || removeOfficeMutation.isPending}
                            onClick={() => assignOfficeMutation.mutate({ office_id: office.office_id, is_primary: true })}>
                            Jadikan utama
                          </Button>}
                        <Button
                          size="sm"
                          variant="ghost"
                          aria-label="Remove office" data-tooltip="Hapus lokasi"
                          onClick={() => setPendingAction({
                            title: "Remove office assignment",
                            description: `Remove ${employee.full_name} from ${office.office_name ?? "this office"}? This may affect scope and scheduling.`,
                            confirmLabel: "Remove office",
                            destructive: true,
                            run: () => removeOfficeMutation.mutateAsync(office.office_id),
                          })}
                        >
                          <Trash2 className="size-4 text-destructive" />
                        </Button>
                        </div>
                      ) : null}
                    </div>
                  ))
                ) : (
                  <EmptyState title="Belum ada lokasi kerja" description="Tambahkan lokasi penugasan karyawan dari daftar lokasi operasional." />
                )}
              </div>
            </CardContent>
          </Card>
          {(isHrAdmin || isSuperAdmin) && !!officesQuery.data?.length &&
            <DirectShift key={employee.id} employee={employee} offices={officesQuery.data} />}
        </TabsContent>

        {canManageAccount ? <TabsContent value="account">
          <Card>
            <CardHeader>
              <CardTitle>Account & roles</CardTitle>
              <CardDescription>Manage login access, password resets, and role grants. Dangerous actions require confirmation.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {accountQuery.isPending ? <LoadingBlock label="Loading account…" /> : account ? (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border p-3">
                    <div>
                      <p className="text-xs text-muted-foreground">Email login</p>
                      <p className="font-medium">{account.email}</p>
                      <p className="text-xs text-muted-foreground">User ID: {account.user_id}</p>
                    </div>
                    <div className="flex items-center gap-3">
                      {!editingLoginEmail && !account.roles?.some((role) => role.name === "super_admin") ? (
                        <Button variant="outline" onClick={() => {
                          loginEmailForm.reset({ email: account.email });
                          setEditingLoginEmail(true);
                        }}>Ubah email login</Button>
                      ) : null}
                      <StatusBadge value={account.is_active ? "active" : "inactive"} />
                      {canManageAccount ? (
                        <div className="flex items-center gap-2 text-sm">
                          <span>Active</span>
                          <Switch
                            checked={Boolean(account.is_active)}
                            aria-label="Account active"
                            onCheckedChange={(checked) => setPendingAction({
                              title: checked ? "Activate account" : "Deactivate account",
                              description: checked ? `Allow ${account.email} to sign in.` : `Prevent ${account.email} from signing in. This takes effect immediately.`,
                              confirmLabel: checked ? "Activate" : "Deactivate",
                              destructive: !checked,
                              run: () => accountStatusMutation.mutateAsync(checked),
                            })}
                          />
                        </div>
                      ) : null}
                    </div>
                  </div>
                  {editingLoginEmail ? (
                    <form className="space-y-3 rounded-md border p-3" onSubmit={loginEmailForm.handleSubmit(({ email }) => {
                      const normalized = email.toLowerCase();
                      if (normalized === account.email.toLowerCase()) {
                        loginEmailForm.setError("email", { message: "Masukkan email login yang berbeda." });
                        return;
                      }
                      setPendingAction({
                        title: "Ubah email login?",
                        description: `Setelah disimpan, pengguna akan masuk dengan ${normalized} dan kata sandi yang sama.`,
                        confirmLabel: "Simpan email login",
                        run: async () => {
                          try {
                            await loginEmailMutation.mutateAsync(normalized);
                          } catch (error) {
                            if (error instanceof ApiError && error.status === 409) {
                              loginEmailForm.setError("email", { message: "Email ini sudah digunakan." });
                            }
                          }
                        },
                      });
                    })}>
                      <FormField label="Email login baru" htmlFor="new_login_email" error={loginEmailForm.formState.errors.email?.message} required>
                        <Input id="new_login_email" type="email" autoComplete="off" maxLength={255} {...loginEmailForm.register("email")} />
                      </FormField>
                      <div className="flex gap-2">
                        <Button type="submit" disabled={loginEmailMutation.isPending}>Lanjutkan</Button>
                        <Button type="button" variant="ghost" onClick={() => setEditingLoginEmail(false)}>Batal</Button>
                      </div>
                    </form>
                  ) : null}

                  <div className="space-y-2">
                    <p className="text-sm font-medium">Roles</p>
                    <div className="flex flex-wrap gap-2">
                      {(account.roles ?? []).length ? (account.roles ?? []).map((role: any) => (
                        <span key={role.id} className="inline-flex items-center gap-1 rounded-full bg-muted px-2.5 py-1 text-xs">
                          {role.name}
                          {canManageAccount ? (
                            <button
                              type="button"
                              className="ml-1 rounded-full p-0.5 hover:bg-destructive/10 hover:text-destructive"
                              aria-label={`Remove role ${role.name}`}
                              onClick={() => setPendingAction({
                                title: "Remove role",
                                description: `Sebelum · ${currentAccess}. Sesudah · ${grantLabels.filter(g => g.id !== role.id).map(g => g.label).join(", ") || "Tanpa peran"}. Sesi lama akan berakhir.`,
                                confirmLabel: "Remove role",
                                destructive: true,
                                run: () => removeRoleMutation.mutateAsync(role.id),
                              })}
                            >×</button>
                          ) : null}
                        </span>
                      )) : <p className="text-sm text-muted-foreground">No roles assigned.</p>}
                    </div>
                    {canManageAccount && canReadRoles ? (
                      <div className="flex flex-col gap-2">
                        {rolesQuery.isError ? (
                          <Alert variant="destructive">
                            Daftar peran gagal dimuat. <button type="button" className="underline" onClick={() => void rolesQuery.refetch()}>Coba lagi</button>
                          </Alert>
                        ) : null}
                        <Select value={newRoleId} onChange={(event) => {
                          setNewRoleId(event.target.value);
                          setRoleOfficeId("");
                        }} aria-label="Pilih peran" disabled={rolesQuery.isPending || rolesQuery.isError}>
                          <option value="">{rolesQuery.isPending ? "Memuat peran…" : "Pilih peran…"}</option>
                          {availableRoles.map((role) => <option key={role.id} value={role.id}>{ROLE_LABELS[role.name] ?? role.name}</option>)}
                        </Select>
                        {selectedRole?.name === "supervisor" ? (
                          <p className="text-sm text-muted-foreground">Untuk persetujuan cuti, tetapkan akun ini sebagai atasan langsung pada profil anggota tim.</p>
                        ) : null}
                        {requiresRoleOffice ? (
                          <>
                            <Select value={roleOfficeId} onChange={(event) => setRoleOfficeId(event.target.value)} aria-label="Lokasi peran">
                              <option value="">Pilih lokasi peran…</option>
                              {roleOffices.map((office) => <option key={office.office_id} value={office.office_id}>{office.office_name}</option>)}
                            </Select>
                            {!officesQuery.isPending && roleOffices.length === 0 ? (
                              <p className="text-sm text-muted-foreground">Belum ada lokasi penugasan yang bisa ditambahkan untuk peran ini.</p>
                            ) : null}
                          </>
                        ) : null}
                        <Button
                          type="button"
                          variant="secondary"
                          className="self-start"
                          disabled={!selectedRole || (requiresRoleOffice && !roleOffices.some((office) => office.office_id === roleOfficeId))}
                          onClick={() => {
                            if (!selectedRole) return;
                            const roleLabel = ROLE_LABELS[selectedRole.name] ?? selectedRole.name;
                            const office = roleOffices.find((item) => item.office_id === roleOfficeId);
                            setPendingAction({
                              title: "Add role",
                              description: `Sebelum · ${currentAccess}. Sesudah · ${[...grantLabels.map(g => g.label), roleLabel + (office ? " · " + office.office_name : "")].join(", ")}.`,
                              confirmLabel: "Add role",
                              run: () => addRoleMutation.mutateAsync({
                                name: selectedRole.name,
                                organization_id: employee.organization_id,
                                ...(requiresRoleOffice ? { office_id: roleOfficeId } : {}),
                              }),
                            });
                          }}
                        >
                          Add role
                        </Button>
                      </div>
                    ) : null}
                  </div>

                  {canManageAccount ? (
                    <Button
                      variant="outline"
                      onClick={() => setPendingAction({
                        title: "Reset password",
                        description: `Generate a new temporary password for ${account.email}? The old password will stop working.`,
                        confirmLabel: "Reset password",
                        destructive: true,
                        run: async () => { await resetPasswordMutation.mutateAsync(); },
                      })}
                    >
                      <KeyRound /> Reset password
                    </Button>
                  ) : null}
                </>
              ) : canManageAccount ? (
                <form className="space-y-4" onSubmit={accountForm.handleSubmit((values) => createAccountMutation.mutate(values))}>
                  {accountQuery.isError && (accountQuery.error as ApiError).status !== 404 ? (
                    <Alert variant="destructive">{(accountQuery.error as Error).message}</Alert>
                  ) : (
                    <Alert variant="info">No user account is linked to this employee. Create one to enable sign-in.</Alert>
                  )}
                  <div className="grid gap-4 sm:grid-cols-2">
                    <FormField label="Account email" htmlFor="account_email" error={accountForm.formState.errors.email?.message} required>
                      <Input id="account_email" type="email" {...accountForm.register("email")} />
                    </FormField>
                    <FormField label="Temporary password" htmlFor="account_password" error={accountForm.formState.errors.password?.message} required hint="Minimum 12 characters.">
                      <Input id="account_password" type="password" {...accountForm.register("password")} />
                    </FormField>
                  </div>
                  <Button type="submit" disabled={createAccountMutation.isPending}>Create account</Button>
                </form>
              ) : (
                <p className="text-sm text-muted-foreground">No account details available for your role.</p>
              )}
            </CardContent>
          </Card>
        </TabsContent> : null}

        {canReadAttendance ? <TabsContent value="attendance">
          <Card>
            <CardHeader>
              <CardTitle>Recent attendance</CardTitle>
              <CardDescription>Attendance module removed.</CardDescription>
            </CardHeader>
            <CardContent>
              <EmptyState title="No attendance records" description="Attendance history is no longer available." />
            </CardContent>
          </Card>
        </TabsContent> : null}
      </Tabs>

      <ConfirmDialog
        open={Boolean(pendingAction)}
        onOpenChange={(open) => !open && setPendingAction(null)}
        title={pendingAction?.title ?? "Confirm"}
        description={pendingAction?.description ?? ""}
        confirmLabel={pendingAction?.confirmLabel}
        destructive={pendingAction?.destructive}
        pending={confirming}
        onConfirm={runPendingAction}
      />
    </div>
  );
}

function DirectShift({ employee, offices }: { employee: Employee; offices: EmployeeOffice[] }) {
  const [selected, setSelected] = useState("");
  const site = offices.length === 1 ? offices[0].office_id : selected;
  const { toast } = useToast();
  const options = useQuery({
    queryKey: ["shifts", "direct", employee.organization_id, site],
    enabled: !!site,
    queryFn: async () => {
      const items: Shift[] = [];
      for (let page = 1; ; page++) {
        const result = await api.get<Paginated<Shift>>(endpoints.shifts.list, {
          params: { organization_id: employee.organization_id, office_id: site, status: "active", page, page_size: 100 },
        });
        items.push(...result.items);
        if (page >= result.pages) return items;
      }
    },
  });
  const assign = useMutation({
    mutationFn: (form: FormData) => api.post(`admin/shifts/assignments/${employee.id}`, {
      office_id: site, shift_id: form.get("shift"), effective_from: form.get("start"), effective_until: form.get("end"),
    }),
    onSuccess: () => toast({ title: "Penugasan shift disimpan", variant: "success" }),
  });
  return (
    <Card className="mt-4">
      <CardHeader><CardTitle>Penugasan shift langsung</CardTitle></CardHeader>
      <CardContent>
        <form className="grid gap-4 text-sm sm:grid-cols-2" onSubmit={e => {
          e.preventDefault();
          assign.mutate(new FormData(e.currentTarget));
        }}>
          <label>Lokasi penugasan
            <Select required value={site} onChange={e => { setSelected(e.target.value); assign.reset(); }}>
              <option value="">Pilih lokasi</option>
              {offices.map(o => <option key={o.office_id} value={o.office_id}>{o.office_name} · {o.office_code}</option>)}
            </Select>
          </label>
          <label>Template shift
            <Select key={site} name="shift" required disabled={!options.data?.length}>
              <option value="">Pilih template aktif</option>
              {options.data?.map(row => <option key={row.id} value={row.id}>
                {row.code} · {row.name} · {row.start_time.slice(0,5)}–{row.end_time.slice(0,5)}
              </option>)}
            </Select>
          </label>
          <label>Mulai berlaku<Input required type="date" name="start" /></label>
          <label>Berlaku sampai<Input required type="date" name="end" /></label>
          {options.data?.length === 0 && <p>Lokasi ini belum memiliki template shift aktif. <Link className="underline"
            href={`/shift-templates?organization_id=${employee.organization_id}&office_id=${site}`}>Buka template shift</Link></p>}
          {options.isError && <p role="alert">Gagal memuat template shift.</p>}
          {assign.isError && <p role="alert">{assign.error.message}</p>}
          <Button disabled={assign.isPending || !options.data?.length}>Simpan penugasan shift</Button>
        </form>
      </CardContent>
    </Card>
  );
}
