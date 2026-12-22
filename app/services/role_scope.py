from app.core.exceptions import ValidationError

SITE_REQUIRED = {"squad_leader", "korlap"}
ORGANIZATION_ONLY = {"employee", "hr_admin"}


def validate_role_scope(role: str, office_id) -> None:
    if role in SITE_REQUIRED and office_id is None:
        raise ValidationError("Pilih lokasi pemberian peran untuk Danru atau Korlap.")
    if role in ORGANIZATION_ONLY and office_id is not None:
        raise ValidationError("Peran Karyawan dan HR tidak menggunakan lokasi pemberian peran.")
