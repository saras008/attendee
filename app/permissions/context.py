from dataclasses import dataclass, field, replace
from uuid import UUID

from app.models.entities import User

SUPER_ADMIN = "super_admin"
HR_ADMIN = "hr_admin"
OFFICE_ADMIN = "office_admin"
SUPERVISOR = "supervisor"
EMPLOYEE = "employee"
AUDITOR = "auditor"
SQUAD_LEADER = "squad_leader"
BUJP_ADMIN = "bujp_admin"
CLIENT_VIEWER = "client_viewer"
KORLAP = "korlap"

# Roles that decide leave for the employees whose manager_id points at them, and may be assigned as managers.
DIRECT_REPORT_REVIEW_ROLES = frozenset({SUPERVISOR, SQUAD_LEADER, KORLAP})

COMMAND_ROLES = {SQUAD_LEADER, KORLAP}
OFFICE_SCOPED_MANAGEMENT_ROLES = {OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER, KORLAP}
READ_ONLY_ROLES = {AUDITOR, CLIENT_VIEWER}
POSITION_READ_ROLES = {
    SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, SUPERVISOR, AUDITOR,
    SQUAD_LEADER, BUJP_ADMIN, KORLAP,
}
POSITION_METRICS_ROLES = {SUPER_ADMIN, HR_ADMIN}
EMPLOYEE_READ_ROLES = {
    SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, SUPERVISOR, AUDITOR, EMPLOYEE,
    SQUAD_LEADER, BUJP_ADMIN, KORLAP,
}
SHIFT_TEMPLATE_READ_ROLES = {
    SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, SUPERVISOR, AUDITOR,
    SQUAD_LEADER, BUJP_ADMIN, KORLAP,
}
EMPLOYEE_METRICS_ROLES = {SUPER_ADMIN, HR_ADMIN}
BIOMETRIC_READ_ROLES = {
    SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, SUPERVISOR, AUDITOR,
    SQUAD_LEADER, BUJP_ADMIN, KORLAP,
}
BIOMETRIC_DETAIL_ROLES = {SUPER_ADMIN, HR_ADMIN, AUDITOR}
BIOMETRIC_AUDIT_ROLES = {SUPER_ADMIN, HR_ADMIN, AUDITOR}


@dataclass(frozen=True)
class RoleGrantInfo:
    name: str
    organization_id: UUID | None
    office_id: UUID | None


@dataclass
class TenantContext:
    """Authorization context derived from the authenticated user, never from request payloads."""

    user: User
    roles: set[str] = field(default_factory=set)
    grants: list[RoleGrantInfo] = field(default_factory=list)
    employee_id: UUID | None = None
    employee_office_ids: set[UUID] = field(default_factory=set)

    # A foreign grant must never implicitly expand roles or offices in the home tenant.
    other_grants: tuple[RoleGrantInfo, ...] = ()
    report_organization_id: UUID | None = None
    pic_contract_id: UUID | None = None

    @property
    def all_grants(self):
        return (*self.grants, *self.other_grants)

    def for_report(self, organization_id: UUID | None) -> "TenantContext":
        from app.core.exceptions import ForbiddenError

        if self.is_super_admin or organization_id is None or organization_id == self.organization_id:
            return self
        grants = [g for g in self.other_grants if g.organization_id == organization_id]
        if not grants:
            raise ForbiddenError("Organization is outside your scope")
        return replace(
            self, report_organization_id=organization_id, grants=grants, other_grants=(),
            roles={g.name for g in grants}, employee_id=None, employee_office_ids=set(),
        )

    @property
    def can_read_dashboard(self) -> bool:
        return not self.is_client_viewer and bool(self.roles & {
            SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, SUPERVISOR, AUDITOR, BUJP_ADMIN, KORLAP, SQUAD_LEADER,
        })

    @property
    def organization_id(self) -> UUID:
        return self.report_organization_id or self.user.organization_id

    @property
    def is_super_admin(self) -> bool:
        return SUPER_ADMIN in self.roles

    @property
    def is_auditor(self) -> bool:
        return AUDITOR in self.roles and not (
            {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN} & self.roles
        )

    @property
    def is_client_viewer(self) -> bool:
        return CLIENT_VIEWER in self.roles and not (
            {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, BUJP_ADMIN} & self.roles
        )

    @property
    def organization_ids(self) -> set[UUID]:
        ids = {self.organization_id}
        for grant in self.grants:
            if grant.organization_id:
                ids.add(grant.organization_id)
        return ids

    @property
    def office_ids(self) -> set[UUID]:
        return {
            grant.office_id for grant in self.grants
            if grant.name in OFFICE_SCOPED_MANAGEMENT_ROLES and grant.office_id
        }

    @property
    def organization_wide_reports(self) -> bool:
        if self.is_super_admin or HR_ADMIN in self.roles:
            return True
        return AUDITOR in self.roles and any(
            g.name == AUDITOR and g.organization_id == self.organization_id and not g.office_id
            for g in self.grants
        )

    @property
    def report_office_ids(self) -> set[UUID]:
        sites = self.office_ids | {
            g.office_id for g in self.grants if g.name in {SUPERVISOR, AUDITOR} and g.office_id
        }
        return sites or self.employee_office_ids

    def can_read_report_office(self, organization_id: UUID, office_id: UUID) -> bool:
        return self.can_access_organization(organization_id) and (
            self.organization_wide_reports or office_id in self.report_office_ids
        )

    def can_access_organization(self, organization_id: UUID) -> bool:
        return self.is_super_admin or organization_id in self.organization_ids

    def can_manage_organization(self, organization_id: UUID) -> bool:
        if self.is_super_admin:
            return True
        if HR_ADMIN not in self.roles:
            return False
        return organization_id in self.organization_ids

    def can_access_office(
        self, organization_id: UUID, office_id: UUID, target_office_ids: set[UUID] | None = None
    ) -> bool:
        if self.is_super_admin:
            return True
        if not self.can_access_organization(organization_id):
            return False
        if HR_ADMIN in self.roles or AUDITOR in self.roles:
            return True
        if self.roles & {OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER, KORLAP, SUPERVISOR, CLIENT_VIEWER}:
            allowed = self.office_ids or self.employee_office_ids
            return office_id in allowed or bool(target_office_ids and target_office_ids & allowed)
        if EMPLOYEE in self.roles and self.employee_id:
            return office_id in self.employee_office_ids
        return False

    def can_manage_office(self, organization_id: UUID, office_id: UUID) -> bool:
        if self.is_super_admin:
            return True
        if not self.can_access_organization(organization_id):
            return False
        if HR_ADMIN in self.roles:
            return True
        if self.roles & {OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER, KORLAP}:
            return office_id in (self.office_ids or self.employee_office_ids)
        return False

    def can_access_employee(
        self,
        organization_id: UUID,
        employee_id: UUID,
        manager_id: UUID | None,
        target_office_ids: set[UUID] | None = None,
    ) -> bool:
        if self.is_super_admin:
            return True
        if not self.can_access_organization(organization_id):
            return False
        if HR_ADMIN in self.roles or AUDITOR in self.roles:
            return True
        if OFFICE_ADMIN in self.roles or self.roles & {BUJP_ADMIN, SQUAD_LEADER, KORLAP}:
            allowed = self.office_ids or self.employee_office_ids
            return bool(target_office_ids and target_office_ids & allowed)
        if SUPERVISOR in self.roles and self.employee_id:
            return manager_id == self.employee_id
        if EMPLOYEE in self.roles or not self.roles:
            return self.employee_id == employee_id
        return False

    def can_manage_employee(
        self, organization_id: UUID, target_office_ids: set[UUID] | None = None
    ) -> bool:
        if self.is_super_admin:
            return True
        if not self.can_access_organization(organization_id):
            return False
        if HR_ADMIN in self.roles:
            return True
        if self.roles & {OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER, KORLAP}:
            allowed = self.office_ids or self.employee_office_ids
            return bool(target_office_ids and target_office_ids & allowed)
        return False

    def assert_org_access(self, organization_id: UUID) -> None:
        from app.core.exceptions import ForbiddenError

        if not self.can_access_organization(organization_id):
            raise ForbiddenError("Cross-organization access is not allowed")

    def assert_org_manage(self, organization_id: UUID) -> None:
        from app.core.exceptions import ForbiddenError

        if not self.can_manage_organization(organization_id):
            raise ForbiddenError("Organization management permission required")

    def assert_read_only(self) -> None:
        from app.core.exceptions import ForbiddenError

        if self.is_auditor or self.is_client_viewer:
            raise ForbiddenError("Read-only access")
