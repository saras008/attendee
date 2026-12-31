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

`GET /api/v1/client-portal/overview` returns live attendance, today's roster,
Security patrol counts and logs only where Security is contracted, Cleaning
area/checklist/inspection counts and open issue counts only where Cleaning is
contracted, and Manpower BKO replacement counts only where Manpower is
contracted. `service_metrics` contains entries only for active contracted
service lines and is scoped to the client's authorized offices. Daily counts
use the provider organization's timezone.

Approved billing rows are scoped to contracted offices and services. Draft or
pending billing runs are never returned. The UI hides service filters when
there is only one contracted service and renders service-specific monitoring
only for services in the API response. It does not substitute sample data when
the API fails. There is no generic client approval workflow yet; do not show
mock approvals or approval actions as operational features.

Attendance is only attributed to a client service when a matching current
roster assignment exists; unassigned attendance is omitted for client accounts
because its service line cannot be safely determined. Biometric images and
attendance evidence are not exposed by this portal.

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
**Rekap** and **Tata kelola** are denied for client viewers, and client
monitoring figures are never merged with internal
`/api/v1/admin/dashboard/summary` figures.
