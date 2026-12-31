from sqlalchemy import select

from app.core.exceptions import ForbiddenError, ValidationError
from app.models.entities import Role, User, UserRole
from app.permissions.context import SUPER_ADMIN

SITE_REQUIRED = {"squad_leader", "korlap"}
ORGANIZATION_ONLY = {"employee", "hr_admin"}


def validate_role_scope(role: str, office_id) -> None:
    if role in SITE_REQUIRED and office_id is None:
        raise ValidationError("Pilih lokasi pemberian peran untuk Danru atau Korlap.")
    if role in ORGANIZATION_ONLY and office_id is not None:
        raise ValidationError("Peran Karyawan dan HR tidak menggunakan lokasi pemberian peran.")


async def protect_super_admin(db, ctx, user, *, removing_access=False):
    """Serialize removal of global access across account management entrypoints."""
    role_id = await db.scalar(select(Role.id).join(UserRole, UserRole.role_id == Role.id).where(
        Role.name == SUPER_ADMIN, UserRole.user_id == user.id).limit(1))
    if not role_id:
        return False
    if not ctx.is_super_admin:
        raise ForbiddenError("Hanya Super Admin yang dapat mengelola akun Super Admin.")
    if removing_access:
        if user.id == ctx.user.id:
            raise ForbiddenError("Anda tidak dapat menonaktifkan akun sendiri.")
        await db.scalar(select(Role.id).where(Role.id == role_id).with_for_update())
        other = await db.scalar(select(User.id).join(UserRole, UserRole.user_id == User.id).where(
            UserRole.role_id == role_id, User.is_active.is_(True), User.id != user.id,
            User.deleted_at.is_(None)).limit(1))
        if not other:
            raise ValidationError("Super Admin aktif terakhir harus dipertahankan.")
    return True
