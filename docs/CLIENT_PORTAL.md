# Client Portal

> Untuk mode outsourcing, gunakan [spesifikasi Driver](driver-outsourcing.md) dan [ADR 0023](adr/0023-driver-outsourcing.md). Ketentuan kendaraan, perjalanan dan cadangan di bawah berlaku untuk mode lama.


The shared overview is read-only. The Driver portal allows explicitly authorized client actions. Each client company is a separate record under
the service provider organization, and its active service contracts define the
locations and service lines visible to its client-viewer accounts.
Client viewers do not receive the provider's internal position catalog; position
titles and employee assignments remain in the provider administration portal.

Supported service lines are `security`, `cleaning`, `manpower` and `driver`. A client can
have several services assigned to
different offices. Contract start/end dates and status are enforced by the
overview endpoint.

## Driver

`GET /api/v1/driver/portal` returns assigned drivers, vehicle plates, duty status and journey summaries for active contracts in scope. The response excludes passenger names, detailed location evidence, biometrics and payroll. Driver-only accounts open `/driver/portal` directly.

HR assigns Viewer, PIC Operasional or PIC Utama on the existing customer membership. Both PIC roles may send orders through `POST /api/v1/driver/orders`. Only PIC Utama may confirm or return a claim through `POST /api/v1/driver/portal/overtime/{record_id}`. The server checks the submitted version and contract from the attendance record. See the [local release guide](driver-rilis-lokal.md).

## Provisioning

1. Create the client user's account in the provider organization and grant the
   `client_viewer` role.
2. As a `super_admin` or `hr_admin`, create a customer using
   `POST /api/v1/client-portal/admin/customers`.
3. Assign users and contract rows using
   `PUT /api/v1/client-portal/admin/customers/{customer_id}/configuration`.
   A contract row binds one service line and office to a date range. Replacing
   this configuration replaces the full user and contract lists.
4. Use `GET /api/v1/client-portal/admin/customers` to review the current
   assignments. Customer changes are audit logged.

Example create request:

```json
{
  "name": "Customer Company",
  "code": "CUSTOMER",
  "user_ids": ["00000000-0000-0000-0000-000000000001"],
  "contracts": [
    {
      "office_id": "00000000-0000-0000-0000-000000000002",
      "service_line": "security",
      "contract_reference": "SEC-2026-01",
      "start_date": "2026-01-01",
      "end_date": null,
      "status": "active"
    },
    {
      "office_id": "00000000-0000-0000-0000-000000000002",
      "service_line": "cleaning",
      "contract_reference": "CLN-2026-01",
      "start_date": "2026-01-01",
      "end_date": null,
      "status": "active"
    }
  ]
}
```

Apply database changes with `alembic upgrade head` before deploying the portal.
The client user's existing office grants, when present, further narrow (never
expand) contract-based office access.

## Portal data

For client viewers, `GET /api/v1/client-portal/overview` returns only aggregate
metrics. No names, attendance evidence, roster details, patrol logs, or billing
rows are returned. Approval of a billing run does not establish publication or
a Finance grant. The general portal requires `CLIENT_PORTAL_ENABLED`, a company
in `CLIENT_PORTAL_PILOT_IDS` in production, membership in that company, a
client-viewer grant, and an active contract. Driver client endpoints also
enforce this pilot list, including during administrative settlement. Provider
access is independent of client pilot membership.

Each site's local day determines service availability, roster dates, patrol
scans, Cleaning activity and verified Manpower output counts. When different
companies share the same service and site on the same date, ordinary roster
records lack a customer identifier. Access is denied for ambiguous scopes.
Driver records use explicit contract references and a separate portal.

The portal shows `need`, `filled`, `shortfall`, `replacement_bko` and
`coverage_pct` for running roster duties. Staffing targets and slot assignment
use the dashboard calculation. Estimates from scheduled duties are labelled.
Only matched attendance records can fill a duty. A separate legacy
`on_duty_count` includes unclosed records with an attributable service on
a duty date within the live contract. It is not the coverage numerator.
Manpower totals count verified output records, without adding incompatible
units. Cleaning issue counts are limited to today's assignments and activities.

The admin dashboard also summarizes active contracted services by service
line. It reports active customer, contract, and site counts, plus roster and
service-specific operational totals for the selected date range. Operational
totals are restricted to active contracted sites within the requester's
authorized organization and office scope.

## Relationship to the Laporan tab

`GET /api/v1/client-portal/overview` remains the only authoritative live data
source for `client_viewer` accounts. In the `/reports` hub
(`docs/adr/0003-sumber-dan-mode-laporan.md`), a `client_viewer` opens
**Monitoring Operasional** through nav access granted by `client_portal.read`
and receives this same contract-scoped payload;
**Rekap** and its exports are constrained to approved aggregate columns.
**Tata kelola** is denied for client viewers. Client monitoring figures are never merged with internal
`/api/v1/admin/dashboard/summary` figures.
