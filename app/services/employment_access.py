"""Employee-bound authority. Caller holds the employee lock and owns the transaction."""

from sqlalchemy import delete, select, update

from app.core.exceptions import ConflictError, ForbiddenError
from app.models.entities import (
    ClientCompanyUser,
    Employee,
    EmploymentExit,
    Office,
    PersonalBinding,
    PlacementChange,
    RefreshToken,
    Role,
    User,
    UserDevice,
    UserRole,
    WebBrowser,
    utcnow,
)
from app.services.audit_service import log_audit
from app.services.independent_review import account_review
from app.services.personal_bindings import restrict_binding


async def invalidate(db, user):
    user.token_version += 1
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


async def scopes(db, person):
    rows = await db.execute(
        select(UserRole, Role.name, Office.name)
        .select_from(UserRole)
        .outerjoin(
            Office,
            (Office.id == UserRole.office_id) & (Office.organization_id == person.organization_id),
        )
        .join(Role, Role.id == UserRole.role_id)
        .where(
            UserRole.user_id == person.user_id, UserRole.organization_id == person.organization_id
        )
        .order_by(UserRole.id)
    )
    return [
        {
            "id": str(g.id),
            "role": name,
            "organization": str(g.organization_id),
            "site": label,
            "office": str(g.office_id) if g.office_id else None,
        }
        for g, name, label in rows
    ]


async def review_removal(db, ctx, person, site, details=None):
    if not person.user_id:
        return
    user = await db.get(User, person.user_id, with_for_update=True)
    if not any(g["office"] == str(site) for g in await scopes(db, person)):
        return
    if person.user_id == ctx.user.id or not (
        ctx.is_super_admin
        or any(
            g.name == "hr_admin" and g.organization_id == person.organization_id and not g.office_id
            for g in ctx.grants
        )
    ):
        raise ForbiddenError("Pencabutan peran memerlukan petugas HR lain dalam organisasi ini")
    await account_review(db, ctx, user, "Cabut akses lokasi", [str(site), details])


async def remove_site(db, person, site, actor):
    if not person.user_id:
        return
    user = await db.get(User, person.user_id, with_for_update=True)
    if user.organization_id != person.organization_id:
        raise ForbiddenError("Organisasi akun berbeda")
    before = await scopes(db, person)
    removed = [g for g in before if g["office"] == str(site)]
    if not removed:
        return
    if actor == user.id:
        raise ForbiddenError("Perubahan akses sendiri tidak diizinkan")
    await db.execute(
        delete(UserRole).where(
            UserRole.user_id == user.id,
            UserRole.organization_id == person.organization_id,
            UserRole.office_id == site,
        )
    )
    await invalidate(db, user)
    await log_audit(
        db,
        None,
        actor_id=actor,
        organization_id=person.organization_id,
        action="employee.site_access_removed",
        resource_type="user_account",
        resource_id=user.id,
        before={"roles": before},
        after={"roles": await scopes(db, person)},
    )


def scheduled(person):
    return select(EmploymentExit).where(
        EmploymentExit.employee_id == person.id,
        EmploymentExit.organization_id == person.organization_id,
        EmploymentExit.state == "scheduled",
    )


async def end_access(db, person, actor, *, returning=False, job=None):
    org = person.organization_id
    if not returning:
        immediate = job is None
        job = job or await db.scalar(scheduled(person).with_for_update())
        if not job:
            job = EmploymentExit(employee_id=person.id, organization_id=org, actor_id=actor)
            db.add(job)
        if immediate:
            job.actor_id = actor
            job.effective_at = utcnow()
        job.state = "handover"
        person.acting_manager_id = person.acting_from = person.acting_until = None
        await db.execute(
            update(Employee)
            .where(Employee.organization_id == org, Employee.acting_manager_id == person.id)
            .values(acting_manager_id=None, acting_from=None, acting_until=None)
        )
        await db.execute(
            update(PlacementChange)
            .where(
                PlacementChange.employee_id == person.id,
                PlacementChange.organization_id == org,
                PlacementChange.state == "scheduled",
            )
            .values(state="cancelled")
        )
    if not person.user_id:
        return
    user = await db.get(User, person.user_id, with_for_update=True)
    if user.organization_id != org:
        raise ConflictError("Organisasi akun berbeda")
    before = await scopes(db, person)
    await db.execute(
        delete(UserRole).where(
            UserRole.user_id == user.id,
            (UserRole.organization_id == org) | UserRole.organization_id.is_(None),
        )
    )
    await db.execute(
        delete(ClientCompanyUser).where(
            ClientCompanyUser.user_id == user.id, ClientCompanyUser.organization_id == org
        )
    )
    await db.execute(
        update(WebBrowser).where(WebBrowser.user_id == user.id).values(trusted_until=utcnow())
    )
    await db.execute(
        update(UserDevice)
        .where(
            UserDevice.user_id == user.id,
            UserDevice.organization_id == org,
            UserDevice.status == "active",
        )
        .values(
            status="revoked", revoked_by=actor, revoked_at=utcnow(), revoke_reason="employment_end"
        )
    )
    for key in list(
        await db.scalars(
            select(PersonalBinding.id).where(
                PersonalBinding.user_id == user.id,
                PersonalBinding.organization_id == org,
                PersonalBinding.ended_at.is_(None),
            )
        )
    ):
        await restrict_binding(
            db, user=user, binding_id=key, actor_id=actor, reason="employment_end", state="revoked"
        )
    await log_audit(
        db,
        None,
        actor_id=actor,
        organization_id=org,
        action="employee.access_cleared",
        resource_type="user_account",
        resource_id=user.id,
        before={"roles": before},
        after={"returning": returning},
    )
