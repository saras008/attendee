"""Resolve operational reviewers from active grants in the current organization."""
from collections import defaultdict

from sqlalchemy import select

from app.core.exceptions import ForbiddenError
from app.models.entities import Employee, Role, User, UserRole


class Reviewers:
    def __init__(self, user_id):
        self.user = user_id
        self.office = defaultdict(set)
        self.managers = {}
        self.hr = set()
        self.owners = {}
        self.contracts = None
        self.assignments = {}

    def recipients(self, office_id, employee_id, contract=None):
        excluded = {self.owners.get(employee_id)}
        if self.contracts is not None:
            key = contract or self.assignments.get((office_id, employee_id))
            supervisor = self.contracts.get(key)
            if supervisor and supervisor not in excluded:
                return {supervisor}, "placement"
            return self.hr - excluded, "hr_fallback"
        assigned = self.office.get(office_id, set()) - excluded
        if assigned:
            return assigned, "placement"
        manager = self.managers.get(employee_id)
        if manager and manager not in excluded:
            return {manager}, "manager"
        return self.hr - excluded, "hr_fallback"

    def allows(self, office_id, employee_id):
        return self.user in self.recipients(office_id, employee_id)[0]

    def require(self, office_id, employee_id, contract=None):
        recipients, route = self.recipients(office_id, employee_id, contract)
        if self.user not in recipients:
            raise ForbiddenError("Di luar kewenangan pemeriksa Driver.")
        return route


async def reviewers(db, ctx):
    ctx.assert_read_only()
    return await for_organization(db, ctx.organization_id, ctx.user.id)


async def for_organization(db, org, user_id=None):
    scope = Reviewers(user_id)
    rows = await db.execute(select(User.id, Role.name, UserRole.office_id)
        .join(UserRole, UserRole.user_id == User.id).join(Role, Role.id == UserRole.role_id)
        .where(User.organization_id == org, User.is_active, User.deleted_at.is_(None), UserRole.organization_id == org,
               Role.name.in_(("supervisor", "hr_admin", "client_viewer", "auditor"))))
    grants = rows.all()
    excluded = {user for user, role, _ in grants if role in ("client_viewer", "auditor")}
    for user, role, office in grants:
        if user in excluded:
            continue
        if role == "hr_admin" and office is None:
            scope.hr.add(user)
        if role == "supervisor":
            scope.office[office].add(user)
    people = (await db.execute(select(Employee.id, Employee.manager_id, Employee.user_id, Employee.status,
                                      Employee.employment_status, Employee.deleted_at, Employee.service_line)
                               .where(Employee.organization_id == org))).all()
    scope.owners = {p.id: p.user_id for p in people}
    managers = {p.id: p.user_id for p in people if p.user_id in scope.office[None]
                and p.status == "active" and p.employment_status == "active" and not p.deleted_at}
    scope.managers = {p.id: managers[p.manager_id] for p in people if p.manager_id in managers}
    from app.models.entities import Organization
    tenant = await db.get(Organization, org)
    if tenant and not tenant.driver_outsourcing:
        # A site grant for another service cannot displace the Driver manager.
        eligible = {
            p.user_id for p in people
            if p.service_line == "driver" and p.status == "active"
            and p.employment_status == "active" and not p.deleted_at
        }
        for site, supervisors in scope.office.items():
            if site is not None:
                supervisors.intersection_update(eligible)
    if tenant and tenant.driver_outsourcing:
        from uuid import UUID
        from zoneinfo import ZoneInfo

        from app.biometrics.services._common import utcnow
        from app.driver.outsourcing import effective
        from app.driver.placements import contracts, site_team
        today = utcnow().astimezone(ZoneInfo(tenant.timezone)).date()
        scope.contracts = {}
        sites = set()
        for contract, _, _ in await db.execute(contracts(org)):
            office = contract.office_id
            sites.add(office)
            key = (effective(contract, today) or {}).get("supervisor")
            if key and UUID(key) in scope.office[office] | scope.office[None]:
                scope.contracts[str(contract.id)] = UUID(key)
        for member in await site_team(db, org, sites, today):
            scope.assignments[member["office_id"], member["id"]] = member["contract"]
    return scope


async def monitor_enabled(db, ctx, organization):
    """Only organization HR or an active Driver supervisor may monitor the service."""
    if (
        not organization or organization.id != ctx.organization_id or not organization.driver_enabled
        or organization.status != "active" or organization.deleted_at
        or ctx.roles.intersection({"client_viewer", "auditor"})
    ):
        return False
    grants = [grant for grant in ctx.grants if grant.organization_id == organization.id]
    if any(grant.name == "hr_admin" and not grant.office_id for grant in grants):
        return True
    if not any(grant.name == "supervisor" for grant in grants):
        return False
    if organization.driver_outsourcing:
        from zoneinfo import ZoneInfo

        from app.biometrics.services._common import utcnow
        from app.driver.outsourcing import effective
        from app.driver.placements import contracts

        today = utcnow().astimezone(ZoneInfo(organization.timezone)).date()
        return any(
            contract.start_date <= today
            and (not contract.end_date or contract.end_date >= today)
            and (effective(contract, today) or {}).get("supervisor") == str(ctx.user.id)
            and any(
                g.name == "supervisor" and g.office_id in (None, contract.office_id)
                for g in grants
            )
            for contract, _, _ in await db.execute(contracts(organization.id))
        )
    # Legacy teams may have internal drivers without contracted clients.
    if not ctx.employee_id:
        return False
    from sqlalchemy.orm import aliased

    report = aliased(Employee)
    assigned = select(report.id).where(
        report.manager_id == Employee.id,
        report.organization_id == organization.id,
        report.service_line == "driver",
        report.status == "active",
        report.employment_status == "active",
        report.deleted_at.is_(None),
    ).exists()
    return bool(await db.scalar(select(Employee.id).where(
        Employee.id == ctx.employee_id, Employee.user_id == ctx.user.id,
        Employee.organization_id == organization.id, Employee.deleted_at.is_(None),
        Employee.status == "active", Employee.employment_status == "active",
        (Employee.service_line == "driver") | (assigned if any(
            grant.name == "supervisor" and not grant.office_id for grant in grants
        ) else False),
    )))
