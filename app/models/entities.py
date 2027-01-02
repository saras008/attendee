import uuid
from datetime import date, datetime, time, timezone

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index,
    BigInteger, Integer, JSON, LargeBinary, MetaData, String, Text, Time, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint, JSONB, UUID
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy import case
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.core.timezones import DEFAULT_TIMEZONE


def utcnow():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(50))
    address: Mapped[str | None] = mapped_column(Text)
    timezone: Mapped[str] = mapped_column(String(60), default=DEFAULT_TIMEZONE, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    service_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    photo_policy_since: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    photo_policy: Mapped[dict | None] = mapped_column(JSON)
    driver_settings: Mapped[dict | None] = mapped_column(JSON)
    driver_outsourcing: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    driver_enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    selfie_retention_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    selfie_retention_configured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("code", name="uq_organizations_code"),
        CheckConstraint("status IN ('active','inactive')", name="ck_organizations_status"),
        CheckConstraint(
            "service_type IS NULL OR service_type IN ('security','cleaning','manpower')",
            name="ck_organizations_service_type",
        ),
    )


class Office(Base):
    __tablename__ = "offices"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    address: Mapped[str | None] = mapped_column(Text)
    region: Mapped[str | None] = mapped_column(String(50))
    pic_employee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    latitude: Mapped[float] = mapped_column(nullable=False)
    longitude: Mapped[float] = mapped_column(nullable=False)
    geofence_radius: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    geofence_override_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="false"
    )
    timezone: Mapped[str] = mapped_column(String(60), default=DEFAULT_TIMEZONE, nullable=False)
    cleaning_priority_hr_review: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    scheduling_policy: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default=text("'{}'"))
    weekly_scheduled_minutes_limit: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_offices_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_offices_org_id"),
        ForeignKeyConstraint(
            ["organization_id", "pic_employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_offices_pic_employee",
        ),
        CheckConstraint(
            "weekly_scheduled_minutes_limit BETWEEN 0 AND 10080", name="ck_offices_weekly_shift_limit"
        ),
        CheckConstraint("geofence_radius > 0", name="ck_offices_radius"),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_offices_latitude"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_offices_longitude"),
        CheckConstraint("status IN ('active','inactive')", name="ck_offices_status"),
    )


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    binding_migrated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    token_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (UniqueConstraint("organization_id", "id", name="uq_users_org_id"),)


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)


class UserRole(Base):
    __tablename__ = "user_roles"
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=func.gen_random_uuid()
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), index=True, nullable=False
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("roles.id"), index=True, nullable=False
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    office_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("offices.id"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint(
            "user_id", "role_id", "organization_id", "office_id", name="uq_user_role_scope"
        ),
    )


class ClientCompany(Base):
    __tablename__ = "client_companies"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_client_companies_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_client_companies_org_id"),
        CheckConstraint("status IN ('active','inactive')", name="ck_client_companies_status"),
    )


class ClientCompanyUser(Base):
    driver_delegation: Mapped[dict | None] = mapped_column(JSON)
    driver_role: Mapped[str] = mapped_column(String(16), server_default="viewer")
    __tablename__ = "client_company_users"
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    client_company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("user_id", name="uq_client_company_users_user"),
        ForeignKeyConstraint(
            ["organization_id", "client_company_id"],
            ["client_companies.organization_id", "client_companies.id"],
            name="fk_client_company_users_company",
        ),
        ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["users.organization_id", "users.id"],
            name="fk_client_company_users_user",
        ),
    )


class ClientServiceContract(Base):
    __tablename__ = "client_service_contracts"
    photo_export: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    driver_policies: Mapped[list | None] = mapped_column(JSON)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    client_company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    service_line: Mapped[str] = mapped_column(String(20), nullable=False)
    contract_reference: Mapped[str | None] = mapped_column(String(100))
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "client_company_id"],
            ["client_companies.organization_id", "client_companies.id"],
            name="fk_client_service_contracts_company",
        ),
        ForeignKeyConstraint(
            ["organization_id", "office_id"],
            ["offices.organization_id", "offices.id"],
            name="fk_client_service_contracts_office",
        ),
        UniqueConstraint(
            "client_company_id", "office_id", "service_line", "contract_reference",
            name="uq_client_service_contracts_identity",
        ),
        CheckConstraint(
            "service_line IN ('security','cleaning','manpower','driver')",
            name="ck_client_service_contracts_service_line",
        ),
        CheckConstraint("status IN ('active','inactive')", name="ck_client_service_contracts_status"),
        CheckConstraint(
            "end_date IS NULL OR end_date >= start_date",
            name="ck_client_service_contracts_dates",
        ),
        Index(
            "ix_client_service_contracts_active",
            "organization_id", "client_company_id", "office_id", "status",
        ),
    )


class UserDevice(Base):
    __tablename__ = "user_devices"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), index=True, nullable=False)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    device_id_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    device_platform: Mapped[str | None] = mapped_column(String(50))
    device_label: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    bound_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    revoke_reason: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_user_devices_user_status", "user_id", "status"),
        Index("ix_user_devices_hash", "user_id", "device_id_hash"),
        CheckConstraint("status IN ('active','revoked','lost','replaced')", name="ck_user_devices_status"),
    )


class InstallationKey(Base):
    verified_build: Mapped[int | None] = mapped_column(BigInteger)
    model: Mapped[str | None] = mapped_column(String(80))
    os_version: Mapped[str | None] = mapped_column(String(40))
    app_version: Mapped[str | None] = mapped_column(String(40))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __tablename__ = "installation_keys"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    installation_hash: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(128))
    public_key: Mapped[bytes] = mapped_column(LargeBinary)
    assurance: Mapped[str] = mapped_column(String(32))
    purpose: Mapped[str] = mapped_column(String(16))

    __table_args__ = (
        UniqueConstraint("organization_id", "installation_hash", name="uq_installation_hash"),
        UniqueConstraint("organization_id", "fingerprint", name="uq_installation_fingerprint"),
        UniqueConstraint("organization_id", "id", "purpose", name="uq_installation_purpose"),
        CheckConstraint("purpose IN ('personal','kiosk')", name="ck_installation_purpose"),
    )


class PersonalBinding(Base):
    __tablename__ = "personal_bindings"
    queue_report: Mapped[dict | None] = mapped_column(JSONB)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    key_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    purpose: Mapped[str] = mapped_column(String(16), server_default="personal")
    state: Mapped[str] = mapped_column(String(16))
    activated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text)

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"]),
        ForeignKeyConstraint(["organization_id", "employee_id"], ["employees.organization_id", "employees.id"]),
        ForeignKeyConstraint(["organization_id", "key_id", "purpose"],
                             ["installation_keys.organization_id", "installation_keys.id", "installation_keys.purpose"]),
        UniqueConstraint("user_id", "id", name="uq_binding_owner"),
        CheckConstraint("purpose = 'personal'", name="ck_binding_personal"),
        CheckConstraint(
            "(state = 'active' AND suspended_at IS NULL AND ended_at IS NULL) OR "
            "(state = 'suspended' AND suspended_at IS NOT NULL AND ended_at IS NULL) OR "
            "(state IN ('revoked','replaced') AND ended_at IS NOT NULL)", name="ck_binding_lifecycle"),
        *(Index(f"uq_open_binding_{column}", "organization_id", column, unique=True,
                postgresql_where=text("ended_at IS NULL")) for column in ("employee_id", "key_id", "user_id")),
    )


class RefreshToken(Base):
    web_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    monitor_only: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    browser_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    mfa_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    mfa_method: Mapped[str | None] = mapped_column(String(32))
    __tablename__ = "refresh_tokens"
    audience: Mapped[str | None] = mapped_column(String(16))
    binding_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    __table_args__ = (
        ForeignKeyConstraint(["user_id", "browser_id"], ["web_browsers.user_id", "web_browsers.id"], name="fk_refresh_browser"),
        CheckConstraint("browser_id IS NULL OR (audience IS NOT NULL AND audience = 'web')", name="ck_refresh_browser"),
        ForeignKeyConstraint(["user_id", "binding_id"], ["personal_bindings.user_id", "personal_bindings.id"],
                             name="fk_refresh_binding_owner"),
        CheckConstraint(
            "(audience IS NULL AND binding_id IS NULL) OR "
            "(audience IS NOT NULL AND user_device_id IS NULL AND "
            "((audience = 'web' AND binding_id IS NULL) OR (audience = 'mobile' AND binding_id IS NOT NULL)))",
            name="ck_refresh_audience"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), index=True
    )
    user_device_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_devices.id"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Employee(Base):
    __tablename__ = "employees"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    employee_number: Mapped[str] = mapped_column(String(50), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(50))
    gender: Mapped[str | None] = mapped_column(String(20))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    hire_date: Mapped[date | None] = mapped_column(Date)
    employment_type: Mapped[str] = mapped_column(String(30), default="full_time", nullable=False)
    employment_status: Mapped[str] = mapped_column(String(30), default="active", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    service_line: Mapped[str] = mapped_column(
        String(20), default="security", server_default="security", nullable=False, index=True
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    position_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    permanent_manager_id: Mapped[uuid.UUID | None] = mapped_column("manager_id", UUID(as_uuid=True))
    acting_manager_id: Mapped[uuid.UUID | None]
    acting_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acting_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @hybrid_property
    def manager_id(self):
        if self.acting_manager_id and self.acting_from <= utcnow() < self.acting_until:
            return self.acting_manager_id
        return self.permanent_manager_id

    @manager_id.inplace.expression
    @classmethod
    def _effective_manager(cls):
        return case(((cls.acting_from <= func.now()) & (cls.acting_until > func.now()),
                     cls.acting_manager_id), else_=cls.permanent_manager_id).label("manager_id")

    @manager_id.inplace.setter
    def _set_manager(self, value):
        self.permanent_manager_id = value

    @manager_id.inplace.update_expression
    @classmethod
    def _update_manager(cls, value):
        return [(cls.permanent_manager_id, value)]

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), unique=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "acting_manager_id"], ["employees.organization_id", "employees.id"], name="fk_acting_manager"),
        CheckConstraint("(acting_manager_id IS NULL AND acting_from IS NULL AND acting_until IS NULL) OR "
                        "(acting_manager_id IS NOT NULL AND acting_manager_id <> id AND acting_from IS NOT NULL "
                        "AND acting_until IS NOT NULL AND acting_from < acting_until)", name="ck_acting_period"),
        UniqueConstraint("organization_id", "employee_number", name="uq_employees_org_number"),
        UniqueConstraint("organization_id", "email", name="uq_employees_org_email"),
        UniqueConstraint("organization_id", "id", name="uq_employees_org_id"),
        ForeignKeyConstraint(
            ["organization_id", "department_id"],
            ["departments.organization_id", "departments.id"],
            name="fk_employees_department",
        ),
        ForeignKeyConstraint(
            ["organization_id", "position_id"],
            ["positions.organization_id", "positions.id"],
            name="fk_employees_position",
        ),
        ForeignKeyConstraint(
            ["organization_id", "manager_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_employees_manager",
        ),
        ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["users.organization_id", "users.id"],
            name="fk_employees_user",
        ),
        CheckConstraint(
            "employment_status IN ('active','onboarding','on_leave','terminated','draft','suspended','exiting','archived')",
            name="ck_employees_employment_status",
        ),
        CheckConstraint("employment_status NOT IN ('draft','suspended','archived') OR status='inactive'",
                        name="ck_employee_restricted"),
        CheckConstraint("status IN ('active','inactive')", name="ck_employees_status"),
        CheckConstraint(
            "service_line IN ('security','cleaning','manpower','driver')",
            name="ck_employees_service_line",
        ),
    )


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_departments_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_departments_org_id"),
        CheckConstraint("status IN ('active','inactive')", name="ck_departments_status"),
    )


class Position(Base):
    __tablename__ = "positions"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_positions_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_positions_org_id"),
        CheckConstraint("status IN ('active','inactive')", name="ck_positions_status"),
    )


class EmployeeOffice(Base):
    __tablename__ = "employee_offices"
    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id"), primary_key=True
    )
    office_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("offices.id"), primary_key=True
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("uq_employee_primary_site", "employee_id", unique=True, postgresql_where=text("is_primary")),
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_employee_offices_employee",
        ),
        ForeignKeyConstraint(
            ["organization_id", "office_id"],
            ["offices.organization_id", "offices.id"],
            name="fk_employee_offices_office",
        ),
    )


class AttendanceRecord(Base):
    __tablename__ = "attendance_records"
    driver_activities: Mapped[dict | None] = mapped_column(JSON)
    service_line_at_entry: Mapped[str | None] = mapped_column(String(20))
    roster_assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("roster_assignments.id", name="fk_attendance_roster", use_alter=True)
    )
    assignment_review_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id"), index=True
    )
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"))
    attendance_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    latitude: Mapped[float | None] = mapped_column(nullable=True)
    longitude: Mapped[float | None] = mapped_column(nullable=True)
    gps_accuracy: Mapped[float | None] = mapped_column(nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="online", nullable=False)
    verification_metadata: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    schedule_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("work_schedules.id")
    )
    shift_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("shifts.id"))
    attendance_date: Mapped[date | None] = mapped_column(Date, index=True)
    scheduled_check_in: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scheduled_check_out: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actual_check_in: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actual_check_out: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    check_in_status: Mapped[str | None] = mapped_column(String(30))
    check_out_status: Mapped[str | None] = mapped_column(String(30))
    attendance_status: Mapped[str] = mapped_column(
        String(30), default="pending_review", nullable=False, server_default="pending_review"
    )
    late_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False, server_default="0")
    early_departure_minutes: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )
    actual_work_minutes: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )
    target_work_minutes: Mapped[int | None] = mapped_column(Integer)
    applied_break_minutes: Mapped[int | None] = mapped_column(Integer)
    applied_grace_minutes: Mapped[int | None] = mapped_column(Integer)
    overtime_minutes: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )
    policy_snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    approval_status: Mapped[str] = mapped_column(
        String(30), default="not_required", nullable=False, server_default="not_required"
    )
    employee = relationship("Employee", lazy="raise")

    @property
    def employee_name(self) -> str | None:
        from sqlalchemy import inspect as sa_inspect

        state = sa_inspect(self)
        if "employee" in state.unloaded:
            return None
        return self.employee.full_name if self.employee else None

    @property
    def employee_number(self) -> str | None:
        from sqlalchemy import inspect as sa_inspect

        state = sa_inspect(self)
        if "employee" in state.unloaded:
            return None
        return self.employee.employee_number if self.employee else None

    __table_args__ = (
        UniqueConstraint("employee_id", "idempotency_key", name="uq_attendance_employee_idem"),
        Index("ix_attendance_records_org_occurred", "organization_id", "occurred_at"),
        Index("ix_attendance_records_employee_date", "employee_id", "attendance_date"),
        Index("ix_attendance_records_org_date_status", "organization_id", "attendance_date", "attendance_status"),
        Index(
            "uq_attendance_records_active_workday",
            "employee_id", "attendance_date",
            unique=True,
            postgresql_where=text("attendance_status NOT IN ('rejected','cancelled') AND roster_assignment_id IS NULL"),
        ),
        Index(
            "uq_attendance_active_assignment", "roster_assignment_id", unique=True,
            postgresql_where=text("attendance_status NOT IN ('rejected','cancelled') AND roster_assignment_id IS NOT NULL"),
        ),
        CheckConstraint(
            "attendance_status IN ('present','late','pending_review','rejected','absent','corrected')",
            name="ck_attendance_records_attendance_status",
        ),
        CheckConstraint(
            "approval_status IN ('not_required','pending','approved','rejected','not_applicable')",
            name="ck_attendance_records_approval_status",
        ),
    )


class UserSavedView(Base):
    __tablename__ = "user_saved_views"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    page_key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    filters: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    is_shared: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("user_id", "page_key", "name", name="uq_user_saved_views_user_page_name"),
        Index("ix_user_saved_views_org_shared", "organization_id", "is_shared"),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    before_data: Mapped[dict | None] = mapped_column(JSON)
    after_data: Mapped[dict | None] = mapped_column(JSON)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WorkSchedule(Base):
    __tablename__ = "work_schedules"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    schedule_type: Mapped[str] = mapped_column(String(20), nullable=False)
    timezone: Mapped[str] = mapped_column(String(60), default=DEFAULT_TIMEZONE, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_until: Mapped[date] = mapped_column(Date, nullable=False)
    required_minutes: Mapped[int] = mapped_column(
        Integer, default=480, nullable=False, server_default="480"
    )
    core_start_time: Mapped[time | None] = mapped_column(Time)
    core_end_time: Mapped[time | None] = mapped_column(Time)
    window_start_time: Mapped[time | None] = mapped_column(Time)
    window_end_time: Mapped[time | None] = mapped_column(Time)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_work_schedules_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_work_schedules_org_id"),
        CheckConstraint(
            "schedule_type IN ('fixed','rotating','flexible')", name="ck_work_schedules_type"
        ),
        CheckConstraint(
            "status IN ('active','inactive','archived')", name="ck_work_schedules_status"
        ),
        CheckConstraint("effective_until >= effective_from", name="ck_work_schedules_dates"),
        CheckConstraint("required_minutes BETWEEN 1 AND 1440", name="ck_work_schedules_required"),
    )


class WorkScheduleDay(Base):
    __tablename__ = "work_schedule_days"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    schedule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("work_schedules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    is_working_day: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    start_time: Mapped[time | None] = mapped_column(Time)
    end_time: Mapped[time | None] = mapped_column(Time)
    break_duration_minutes: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )
    grace_period_minutes: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )

    __table_args__ = (
        UniqueConstraint("schedule_id", "weekday", name="uq_work_schedule_days_schedule_weekday"),
        ForeignKeyConstraint(
            ["organization_id", "schedule_id"],
            ["work_schedules.organization_id", "work_schedules.id"],
            name="fk_work_schedule_days_schedule",
        ),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_work_schedule_days_weekday"),
        CheckConstraint("break_duration_minutes >= 0", name="ck_work_schedule_days_break"),
        CheckConstraint("grace_period_minutes >= 0", name="ck_work_schedule_days_grace"),
    )


class ShiftSiteReview(Base):
    """Unassigned legacy templates retained for administrative review."""
    __tablename__ = "shift_site_review"
    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    record_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID]
    office_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("offices.id"))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class Shift(Base):
    office_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("offices.id"), index=True)
    __tablename__ = "shifts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    crosses_midnight: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    break_duration_minutes: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )
    inherit_grace: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    grace_period_minutes: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("office_id", "code", name="uq_shifts_office_code"),
        ForeignKeyConstraint(["organization_id", "office_id"], ["offices.organization_id", "offices.id"], name="fk_shift_site_org"),
        UniqueConstraint("organization_id", "id", name="uq_shifts_org_id"),
        CheckConstraint("status IN ('active','inactive','archived')", name="ck_shifts_status"),
        CheckConstraint("break_duration_minutes >= 0", name="ck_shifts_break"),
    )


class ShiftRotation(Base):
    __tablename__ = "shift_rotations"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    cycle_length_days: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_until: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_shift_rotations_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_shift_rotations_org_id"),
        CheckConstraint("cycle_length_days BETWEEN 1 AND 366", name="ck_shift_rotations_cycle"),
        CheckConstraint("effective_until >= effective_from", name="ck_shift_rotations_dates"),
        CheckConstraint("status IN ('active','inactive','archived')", name="ck_shift_rotations_status"),
    )


class ShiftRotationItem(Base):
    __tablename__ = "shift_rotation_items"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    rotation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shift_rotations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    shift_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        UniqueConstraint("rotation_id", "position", name="uq_shift_rotation_items_position"),
        UniqueConstraint("rotation_id", "shift_id", name="uq_shift_rotation_items_shift"),
        ForeignKeyConstraint(
            ["organization_id", "rotation_id"],
            ["shift_rotations.organization_id", "shift_rotations.id"],
            name="fk_shift_rotation_items_rotation",
        ),
        ForeignKeyConstraint(
            ["organization_id", "shift_id"],
            ["shifts.organization_id", "shifts.id"],
            name="fk_shift_rotation_items_shift",
        ),
        CheckConstraint("position >= 0", name="ck_shift_rotation_items_position"),
    )


class ShiftRotationAssignment(Base):
    __tablename__ = "shift_rotation_assignments"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    rotation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    cycle_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_until: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "rotation_id"],
            ["shift_rotations.organization_id", "shift_rotations.id"],
            name="fk_shift_rotation_assignments_rotation",
        ),
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_shift_rotation_assignments_employee",
        ),
        CheckConstraint("effective_until >= effective_from", name="ck_shift_rotation_assignments_dates"),
        ExcludeConstraint(
            ("employee_id", "="),
            (text("daterange(effective_from, effective_until, '[)')"), "&&"),
            using="gist",
            name="ex_shift_rotation_assignments_no_overlap",
        ),
    )


class EmployeeDailyShift(Base):
    """One scheduled cell in the weekly shift matrix; a null shift_id means OFF."""

    __tablename__ = "employee_daily_shifts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    work_date: Mapped[date] = mapped_column(Date, nullable=False)
    shift_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    additional_shift_ids: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )

    @classmethod
    def includes_shift(cls, shift_id):
        return (cls.shift_id == shift_id) | cls.additional_shift_ids.bool_op("?")(shift_id.cast(Text))

    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "jsonb_typeof(additional_shift_ids) = 'array' AND "
            "(shift_id IS NOT NULL OR additional_shift_ids = '[]'::jsonb) AND "
            "NOT (additional_shift_ids ? shift_id::text)", name="ck_daily_extra_shifts",
        ),
        UniqueConstraint("employee_id", "work_date", name="uq_employee_daily_shifts_employee_date"),
        Index("ix_employee_daily_shifts_org_work_date", "organization_id", "work_date"),
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_employee_daily_shifts_employee",
        ),
        ForeignKeyConstraint(
            ["organization_id", "shift_id"],
            ["shifts.organization_id", "shifts.id"],
            name="fk_employee_daily_shifts_shift",
        ),
    )


class ShiftScheduleWeek(Base):
    """Publish state of one office's shift matrix for one Monday-based week."""

    __tablename__ = "shift_schedule_weeks"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    draft_cells: Mapped[dict[str, dict[str, str | list[str] | None]]] = mapped_column(
        JSON, nullable=False, default=dict, server_default=text("'{}'")
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    patrol_draft_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("organization_id", "office_id", "week_start", name="uq_shift_schedule_weeks_scope"),
        CheckConstraint("status IN ('draft','published')", name="ck_shift_schedule_weeks_status"),
        CheckConstraint("EXTRACT(ISODOW FROM week_start) = 1", name="ck_shift_schedule_weeks_monday"),
        ForeignKeyConstraint(
            ["organization_id", "office_id"],
            ["offices.organization_id", "offices.id"],
            name="fk_shift_schedule_weeks_office",
        ),
    )


class ShiftExceptionRequest(Base):
    __tablename__ = "shift_exception_requests"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    week_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shift_schedule_weeks.id"), index=True)
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    expected_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    follow_up_closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    shortages: Mapped[list[dict]] = mapped_column(JSONB, default=list, server_default="[]")
    employee_ids: Mapped[list[str]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    reason: Mapped[str] = mapped_column(String(500))
    decision_reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EmployeeScheduleAssignment(Base):
    __tablename__ = "employee_schedule_assignments"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    schedule_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_until: Mapped[date] = mapped_column(Date, nullable=False)
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_employee_schedule_assignments_employee",
        ),
        ForeignKeyConstraint(
            ["organization_id", "schedule_id"],
            ["work_schedules.organization_id", "work_schedules.id"],
            name="fk_employee_schedule_assignments_schedule",
        ),
        CheckConstraint("effective_until >= effective_from", name="ck_employee_schedule_dates"),
        ExcludeConstraint(
            ("employee_id", "="),
            (text("daterange(effective_from, effective_until, '[)')"), "&&"),
            using="gist",
            name="ex_employee_schedule_assignments_no_overlap",
        ),
    )


class EmployeeShiftAssignment(Base):
    office_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("offices.id"), index=True)
    __tablename__ = "employee_shift_assignments"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    shift_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_until: Mapped[date] = mapped_column(Date, nullable=False)
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_employee_shift_assignments_employee",
        ),
        ForeignKeyConstraint(
            ["organization_id", "shift_id"],
            ["shifts.organization_id", "shifts.id"],
            name="fk_employee_shift_assignments_shift",
        ),
        CheckConstraint("effective_until >= effective_from", name="ck_employee_shift_dates"),
        ExcludeConstraint(
            ("employee_id", "="),
            (text("daterange(effective_from, effective_until, '[)')"), "&&"),
            using="gist",
            name="ex_employee_shift_assignments_no_overlap",
        ),
    )


class AttendancePolicy(Base):
    __tablename__ = "attendance_policies"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    office_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"))
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    geofence_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    outside_geofence_action: Mapped[str] = mapped_column(String(10), default="review", server_default="review", nullable=False)
    biometric_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    liveness_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    geofence_radius_meters: Mapped[int] = mapped_column(
        Integer, default=100, nullable=False, server_default="100"
    )
    allowed_early_checkin_minutes: Mapped[int] = mapped_column(
        Integer, default=120, nullable=False, server_default="120"
    )
    allowed_late_checkin_minutes: Mapped[int] = mapped_column(
        Integer, default=120, nullable=False, server_default="120"
    )
    grace_period_minutes: Mapped[int] = mapped_column(
        Integer, default=10, nullable=False, server_default="10"
    )
    allow_offline_submission: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    require_hr_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    require_supervisor_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    overtime_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    overtime_minimum_minutes: Mapped[int] = mapped_column(
        Integer, default=30, nullable=False, server_default="30"
    )
    maximum_daily_work_minutes: Mapped[int] = mapped_column(
        Integer, default=720, nullable=False, server_default="720"
    )
    allow_multiple_breaks: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    maximum_break_minutes: Mapped[int] = mapped_column(
        Integer, default=60, nullable=False, server_default="60"
    )
    timezone: Mapped[str] = mapped_column(String(60), default=DEFAULT_TIMEZONE, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_until: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_attendance_policies_org_code"),
        Index("ix_attendance_policies_office", "organization_id", "office_id", "effective_from"),
        ForeignKeyConstraint(
            ["organization_id", "office_id"],
            ["offices.organization_id", "offices.id"],
            name="fk_attendance_policies_office",
        ),
        CheckConstraint("outside_geofence_action IN ('review','reject')", name="ck_attendance_policies_geofence_action"),
        CheckConstraint("geofence_radius_meters > 0", name="ck_attendance_policies_radius"),
        CheckConstraint("effective_until >= effective_from", name="ck_attendance_policies_dates"),
        CheckConstraint("grace_period_minutes >= 0", name="ck_attendance_policies_grace"),
        CheckConstraint("overtime_minimum_minutes >= 0", name="ck_attendance_policies_overtime_min"),
        CheckConstraint("maximum_daily_work_minutes > 0", name="ck_attendance_policies_max_work"),
        CheckConstraint("maximum_break_minutes >= 0", name="ck_attendance_policies_max_break"),
        CheckConstraint("status IN ('active','inactive','archived')", name="ck_attendance_policies_status"),
    )


class AttendanceSession(Base):
    __tablename__ = "attendance_sessions"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    policy_snapshot: Mapped[dict | None] = mapped_column(JSON)
    policy_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    event_type: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="issued", nullable=False)
    session_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    biometric_verification_session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("biometric_verification_session_id", name="uq_attendance_sessions_bio_session"),
        Index(
            "uq_attendance_sessions_active",
            "employee_id", "event_type",
            unique=True,
            postgresql_where=text("status = 'issued'"),
        ),
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_attendance_sessions_employee",
        ),
        ForeignKeyConstraint(
            ["organization_id", "office_id"],
            ["offices.organization_id", "offices.id"],
            name="fk_attendance_sessions_office",
        ),
        CheckConstraint("event_type IN ('check_in','check_out')", name="ck_attendance_sessions_event"),
        CheckConstraint("status IN ('issued','consumed','expired','cancelled')", name="ck_attendance_sessions_status"),
    )


class AttendanceEvent(Base):
    __tablename__ = "attendance_events"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    attendance_record_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("attendance_records.id")
    )
    event_type: Mapped[str] = mapped_column(String(30), nullable=False)
    event_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    server_received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    device_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    latitude: Mapped[float | None] = mapped_column(nullable=True)
    longitude: Mapped[float | None] = mapped_column(nullable=True)
    gps_accuracy_meters: Mapped[float | None] = mapped_column(nullable=True)
    geofence_status: Mapped[str] = mapped_column(String(30), nullable=False)
    geofence_result: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    biometric_verification_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    biometric_status: Mapped[str] = mapped_column(
        String(30), default="not_evaluated", nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    client_event_id: Mapped[str | None] = mapped_column(String(100))
    source: Mapped[str] = mapped_column(String(20), default="online", nullable=False)
    sync_batch_id: Mapped[str | None] = mapped_column(String(100))
    sync_status: Mapped[str | None] = mapped_column(String(30))
    rejection_reason: Mapped[str | None] = mapped_column(String(100))
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("employee_id", "idempotency_key", name="uq_attendance_events_idem"),
        UniqueConstraint("employee_id", "client_event_id", name="uq_attendance_events_client_event"),
        Index("ix_attendance_events_record", "attendance_record_id", "event_timestamp"),
        Index("ix_attendance_events_org_created", "organization_id", "created_at"),
        Index("ix_attendance_events_sync_batch", "organization_id", "employee_id", "sync_batch_id"),
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_attendance_events_employee",
        ),
        CheckConstraint(
            "event_type IN ('check_in','check_out','break_start','break_end')",
            name="ck_attendance_events_type",
        ),
        CheckConstraint(
            "geofence_status IN ('inside','outside','poor_accuracy','unavailable','manual_review')",
            name="ck_attendance_events_geofence",
        ),
        CheckConstraint(
            "biometric_status IN ('not_evaluated','verified','review_required','rejected','not_required')",
            name="ck_attendance_events_biometric",
        ),
        CheckConstraint("source IN ('online','offline','emergency')", name="ck_attendance_events_source"),
        CheckConstraint(
            "sync_status IS NULL OR sync_status IN ('accepted','pending_review','rejected','duplicate')",
            name="ck_attendance_events_sync_status",
        ),
    )


class AttendanceBreak(Base):
    __tablename__ = "attendance_breaks"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    attendance_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("attendance_records.id"), nullable=False, index=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_minutes: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_attendance_breaks_employee",
        ),
        CheckConstraint("status IN ('open','closed','cancelled')", name="ck_attendance_breaks_status"),
        CheckConstraint("duration_minutes >= 0", name="ck_attendance_breaks_duration"),
    )


class AttendanceCorrectionRequest(Base):
    __tablename__ = "attendance_correction_requests"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    attendance_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("attendance_records.id"), nullable=False, index=True
    )
    requested_change: Mapped[dict] = mapped_column(JSON, nullable=False)
    before_snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    approval_status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_attendance_corrections_employee",
        ),
        CheckConstraint(
            "approval_status IN ('pending','approved','rejected','withdrawn')",
            name="ck_attendance_corrections_status",
        ),
    )


class AttendanceApproval(Base):
    __tablename__ = "attendance_approvals"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    attendance_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("attendance_records.id"), nullable=False, index=True
    )
    approver_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    approval_level: Mapped[str] = mapped_column(String(20), nullable=False)
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    comments: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("approval_level IN ('supervisor','office_admin','hr_admin','squad_leader','korlap')", name="ck_attendance_approvals_level"),
        CheckConstraint("decision IN ('approved','rejected')", name="ck_attendance_approvals_decision"),
    )


class AttendanceSyncBatch(Base):
    __tablename__ = "attendance_sync_batches"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    batch_id: Mapped[str] = mapped_column(String(100), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    processing_status: Mapped[str] = mapped_column(String(20), default="processing", nullable=False)
    item_results: Mapped[list | None] = mapped_column(JSON)
    item_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("employee_id", "batch_id", name="uq_attendance_sync_batches_employee_batch"),
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_attendance_sync_batches_employee",
        ),
        CheckConstraint(
            "processing_status IN ('processing','completed','partial','failed')",
            name="ck_attendance_sync_batches_status",
        ),
    )


class AttendanceException(Base):
    __tablename__ = "attendance_exceptions"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    attendance_record_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    attendance_event_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    code: Mapped[str] = mapped_column(String(60), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="warning", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_attendance_exceptions_org_code", "organization_id", "code", "status"),
        CheckConstraint(
            "severity IN ('info','warning','critical')", name="ck_attendance_exceptions_severity"
        ),
        CheckConstraint("status IN ('open','resolved','dismissed')", name="ck_attendance_exceptions_status"),
    )


class CompanyHoliday(Base):
    __tablename__ = "company_holidays"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    holiday_date: Mapped[date] = mapped_column(Date, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    source: Mapped[str] = mapped_column(String(20), default="company", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("organization_id", "holiday_date", "source", name="uq_company_holidays_date_source"),
        UniqueConstraint("organization_id", "id", name="uq_company_holidays_org_id"),
        CheckConstraint("source IN ('public','company')", name="ck_company_holidays_source"),
        CheckConstraint("status IN ('active','inactive')", name="ck_company_holidays_status"),
    )


class LeaveAbsence(Base):
    __tablename__ = "leave_absences"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    leave_type: Mapped[str] = mapped_column(String(40), default="approved_leave", nullable=False)
    source: Mapped[str] = mapped_column(String(40), default="external", nullable=False)
    external_reference: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default="approved", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("organization_id", "source", "external_reference", name="uq_leave_absences_external"),
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_leave_absences_employee",
        ),
        CheckConstraint("end_date >= start_date", name="ck_leave_absences_dates"),
        CheckConstraint("status IN ('approved','cancelled')", name="ck_leave_absences_status"),
    )


class LeaveRequest(Base):
    sick_received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __tablename__ = "leave_requests"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    leave_type: Mapped[str] = mapped_column(String(20), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    days: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(String(500))
    supervisor_reviewed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    supervisor_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    supervisor_note: Mapped[str | None] = mapped_column(String(500))
    leave_absence_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_leave_requests_employee",
        ),
        CheckConstraint("end_date >= start_date", name="ck_leave_requests_dates"),
        CheckConstraint("days >= 1", name="ck_leave_requests_days"),
        CheckConstraint("leave_type IN ('annual','sick','permission')", name="ck_leave_requests_type"),
        CheckConstraint(
            "status IN ('pending','approved','rejected','cancelled')", name="ck_leave_requests_status"
        ),
        Index("ix_leave_requests_employee_dates", "organization_id", "employee_id", "start_date", "end_date"),
    )


class Announcement(Base):
    __tablename__ = "announcements"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True
    )
    office_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    requires_acknowledgement: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "office_id"],
            ["offices.organization_id", "offices.id"],
            name="fk_announcements_office",
        ),
        Index("ix_announcements_org_office", "organization_id", "office_id"),
    )


class AnnouncementReceipt(Base):
    __tablename__ = "announcement_receipts"
    announcement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("announcements.id", ondelete="CASCADE"), primary_key=True
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_announcement_receipts_employee",
        ),
    )


class AttendanceAuditLog(Base):
    __tablename__ = "attendance_audit_logs"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    employee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    attendance_record_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    decision: Mapped[str] = mapped_column(String(30), default="info", nullable=False)
    before_data: Mapped[dict | None] = mapped_column(JSON)
    after_data: Mapped[dict | None] = mapped_column(JSON)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_attendance_audit_org_created", "organization_id", "created_at"),
        CheckConstraint(
            "decision IN ('success','failure','review','info')", name="ck_attendance_audit_decision"
        ),
    )


class BiometricProfile(Base):
    __tablename__ = "biometric_profiles"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    enrollment_status: Mapped[str] = mapped_column(
        String(30), default="not_enrolled", nullable=False
    )
    active_template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("organization_id", "employee_id", name="uq_biometric_profiles_employee"),
        UniqueConstraint("organization_id", "id", name="uq_biometric_profiles_org_id"),
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_biometric_profiles_employee",
        ),
        CheckConstraint(
            "status IN ('active','revoked')", name="ck_biometric_profiles_status"
        ),
        CheckConstraint(
            "enrollment_status IN "
            "('not_enrolled','captured','pending_approval','enrolled','rejected','revoked')",
            name="ck_biometric_profiles_enrollment_status",
        ),
    )


class BiometricTemplate(Base):
    __tablename__ = "biometric_templates"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id"), index=True
    )
    biometric_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("biometric_profiles.id"), index=True
    )
    encrypted_embedding: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    embedding_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    encryption_key_version: Mapped[str] = mapped_column(String(50), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_version: Mapped[str] = mapped_column(String(100), nullable=False)
    embedding_dimension: Mapped[int] = mapped_column(Integer, nullable=False)
    template_status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False
    )
    quality_score: Mapped[float | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_biometric_templates_org_id"),
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_biometric_templates_employee",
        ),
        ForeignKeyConstraint(
            ["organization_id", "biometric_profile_id"],
            ["biometric_profiles.organization_id", "biometric_profiles.id"],
            name="fk_biometric_templates_profile",
        ),
        CheckConstraint(
            "template_status IN ('pending','active','revoked','expired')",
            name="ck_biometric_templates_status",
        ),
        Index(
            "uq_biometric_templates_active_employee",
            "employee_id",
            unique=True,
            postgresql_where=text("template_status = 'active'"),
        ),
        Index("ix_biometric_templates_org_status", "organization_id", "template_status"),
    )


class FaceEnrollmentSession(Base):
    __tablename__ = "face_enrollment_sessions"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id"), index=True
    )
    initiated_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), index=True
    )
    session_token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    nonce_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    challenge_hash: Mapped[str | None] = mapped_column(String(64))
    challenge_type: Mapped[str | None] = mapped_column(String(50))
    challenge_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    challenge_consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(30), default="awaiting_capture", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_face_enrollment_sessions_org_id"),
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_face_enrollment_sessions_employee",
        ),
        CheckConstraint(
            "status IN "
            "('awaiting_capture','captured','submitted','pending_approval',"
            "'approved','rejected','expired','consumed')",
            name="ck_face_enrollment_sessions_status",
        ),
        Index(
            "ix_face_enrollment_sessions_org_status", "organization_id", "status"
        ),
    )


class FaceEnrollmentAttempt(Base):
    __tablename__ = "face_enrollment_attempts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id"), index=True
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("face_enrollment_sessions.id"), index=True
    )
    template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    face_detection_status: Mapped[str] = mapped_column(String(20), nullable=False)
    quality_status: Mapped[str] = mapped_column(String(20), nullable=False)
    liveness_status: Mapped[str] = mapped_column(String(20), nullable=False)
    quality_score: Mapped[float | None] = mapped_column()
    liveness_score: Mapped[float | None] = mapped_column()
    rejection_reason: Mapped[str | None] = mapped_column(String(255))
    model_version: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_face_enrollment_attempts_org_id"),
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_face_enrollment_attempts_employee",
        ),
        CheckConstraint(
            "face_detection_status IN ('accepted','rejected','manual_review')",
            name="ck_face_enrollment_attempts_detection",
        ),
        CheckConstraint(
            "quality_status IN ('accepted','rejected','manual_review')",
            name="ck_face_enrollment_attempts_quality",
        ),
        CheckConstraint(
            "liveness_status IN ('accepted','rejected','manual_review')",
            name="ck_face_enrollment_attempts_liveness",
        ),
    )


class BiometricVerificationSession(Base):
    __tablename__ = "biometric_verification_sessions"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id"), index=True
    )
    session_token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    nonce_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    challenge_hash: Mapped[str | None] = mapped_column(String(64))
    challenge_type: Mapped[str | None] = mapped_column(String(50))
    challenge_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    challenge_consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(20), default="awaiting_capture", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_verification_sessions_org_id"),
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_verification_sessions_employee",
        ),
        CheckConstraint(
            "status IN ('awaiting_capture','consumed','expired')",
            name="ck_verification_sessions_status",
        ),
    )


class BiometricVerificationAttempt(Base):
    __tablename__ = "biometric_verification_attempts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id"), index=True
    )
    verification_session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("biometric_verification_sessions.id")
    )
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False)
    similarity_score: Mapped[float | None] = mapped_column()
    liveness_status: Mapped[str] = mapped_column(String(20), nullable=False)
    liveness_score: Mapped[float | None] = mapped_column()
    model_version: Mapped[str | None] = mapped_column(String(100))
    rejection_reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_verification_attempts_org_id"),
        ForeignKeyConstraint(
            ["organization_id", "employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_verification_attempts_employee",
        ),
        CheckConstraint(
            "verification_status IN ('verified','rejected','review_required')",
            name="ck_verification_attempts_status",
        ),
        Index("ix_verification_attempts_org_created", "organization_id", "created_at"),
    )


class BiometricAuditLog(Base):
    __tablename__ = "biometric_audit_logs"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), index=True
    )
    employee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_biometric_audit_logs_org_created", "organization_id", "created_at"),
        CheckConstraint("result IN ('success','failure','review')", name="ck_biometric_audit_result"),
    )


class AttendanceEvidenceArtifact(Base):
    thumbnail_ready: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    __tablename__ = "attendance_evidence_artifacts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    attendance_record_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("attendance_records.id"), index=True)
    attendance_event_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("attendance_events.id"), index=True)
    artifact_type: Mapped[str] = mapped_column(String(50), nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(20), default="local", nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    # NULL means the artifact was written with environment-configured storage.
    storage_profile_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("storage_profiles.id"), index=True)
    content_type: Mapped[str] = mapped_column(String(100), default="image/jpeg", nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sha256: Mapped[str | None] = mapped_column(String(64))
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    server_received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    latitude: Mapped[float | None] = mapped_column()
    longitude: Mapped[float | None] = mapped_column()
    gps_accuracy_meters: Mapped[float | None] = mapped_column()
    office_name_snapshot: Mapped[str | None] = mapped_column(String(255))
    post_name_snapshot: Mapped[str | None] = mapped_column(String(255))
    watermark_json: Mapped[dict] = mapped_column("watermark", JSON, default=dict, nullable=False)
    retention_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_attendance_evidence_org_created", "organization_id", "created_at"),
        CheckConstraint("artifact_type IN ('clock_in_selfie','clock_out_selfie')", name="ck_attendance_evidence_type"),
        CheckConstraint("storage_backend IN ('local','s3')", name="ck_attendance_evidence_storage"),
    )


class StorageProfile(Base):
    """Superadmin-managed evidence storage target. Older artifacts keep the profile they were written to."""

    __tablename__ = "storage_profiles"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    backend: Mapped[str] = mapped_column(String(20), nullable=False)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    bucket: Mapped[str | None] = mapped_column(String(255))
    region: Mapped[str | None] = mapped_column(String(100))
    endpoint_url: Mapped[str | None] = mapped_column(String(500))
    credentials_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    credentials_nonce: Mapped[bytes | None] = mapped_column(LargeBinary)
    is_active: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("backend IN ('local','s3')", name="ck_storage_profiles_backend"),
        Index(
            "uq_storage_profiles_single_active",
            "is_active",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )


class BiometricModelCatalog(Base):
    __tablename__ = "biometric_model_catalog"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    license_name: Mapped[str] = mapped_column(String(100), nullable=False)
    embedding_dimension: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="available", nullable=False)
    calibration_status: Mapped[str] = mapped_column(
        String(20), default="not_calibrated", nullable=False
    )
    checksum: Mapped[str | None] = mapped_column(String(128))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("name", "version", "kind", name="uq_biometric_model_catalog_identity"),
        CheckConstraint(
            "kind IN ('detector','recognizer','liveness')", name="ck_biometric_model_kind"
        ),
        CheckConstraint(
            "status IN ('available','active','retired')", name="ck_biometric_model_status"
        ),
    )

class RosterPost(Base):
    __tablename__ = "roster_posts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    service_line: Mapped[str] = mapped_column(String(50), default="security", nullable=False)
    require_handover_for_checkout: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, server_default="false")
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("office_id", "code", name="uq_roster_posts_office_code"),
        CheckConstraint("status IN ('active','inactive','archived')", name="ck_roster_posts_status"),
        CheckConstraint("service_line IN ('security','cleaning','manpower','other','driver')", name="ck_roster_posts_service_line"),
    )


class RosterAssignment(Base):
    __tablename__ = "roster_assignments"
    driver_location: Mapped[dict | None] = mapped_column(JSON)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), index=True, nullable=False)
    post_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("roster_posts.id"), index=True, nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id"), index=True, nullable=False)
    shift_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("shifts.id"), index=True)
    service_line: Mapped[str] = mapped_column(String(50), default="security", nullable=False)
    duty_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    planned_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    planned_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="assigned", nullable=False)
    source: Mapped[str] = mapped_column(String(30), default="manual", nullable=False)
    bko_assignment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    previous_employee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    attendance_record_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("attendance_records.id"), unique=True
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        Index("ix_roster_assignments_post_date", "post_id", "duty_date"),
        Index("ix_roster_assignments_office_date", "office_id", "duty_date"),
        UniqueConstraint(
            "organization_id", "office_id", "id",
            name="uq_roster_assignments_org_office_id",
        ),
        CheckConstraint("status IN ('assigned','checked_in','checked_out','completed','missed','replaced','cancelled')", name="ck_roster_assignments_status"),
        CheckConstraint("planned_end > planned_start", name="ck_roster_assignments_window"),
    )


class CleaningArea(Base):
    @property
    def qr_enabled(self):
        return bool(self.qr_policy)

    qr_policy: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    __tablename__ = "cleaning_areas"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True
    )
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    parent_area_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    is_floor: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    workers_required: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    inspection_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    floor_label: Mapped[str | None] = mapped_column(String(80))
    instruction: Mapped[str | None] = mapped_column(Text)
    checklist_items: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    is_priority: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    checklist_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    standard_rollout_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cleaning_standard_rollouts.id"))
    status: Mapped[str] = mapped_column(
        String(20), default="active", server_default="active", nullable=False
    )
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "office_id", "parent_area_id"],
                             ["cleaning_areas.organization_id", "cleaning_areas.office_id", "cleaning_areas.id"],
                             name="fk_cleaning_area_parent"),
        Index("ix_cleaning_areas_parent", "parent_area_id"),
        ForeignKeyConstraint(
            ["organization_id", "office_id"],
            ["offices.organization_id", "offices.id"],
            name="fk_cleaning_areas_office",
        ),
        UniqueConstraint(
            "organization_id", "office_id", "id",
            name="uq_cleaning_areas_org_office_id",
        ),
        UniqueConstraint(
            "organization_id", "office_id", "code",
            name="uq_cleaning_areas_office_code",
        ),
        CheckConstraint("status IN ('active','inactive')", name="ck_cleaning_areas_status"),
    )


class CleaningAreaAssignment(Base):
    occurrence: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    rubric: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    run_group: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    __tablename__ = "cleaning_area_assignments"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True
    )
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    cleaning_area_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    roster_assignment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    planned_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    planned_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, default=0, nullable=False, server_default="0")
    supervisor_employee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    instruction_override: Mapped[str | None] = mapped_column(Text)
    checklist_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    checklist_snapshot: Mapped[list[dict]] = mapped_column(JSON, default=list, server_default=text("'[]'"))
    workers_required: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    inspection_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    replaced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaces_assignment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cleaning_area_assignments.id"))
    standard_rollout_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cleaning_standard_rollouts.id"))
    status: Mapped[str] = mapped_column(
        String(20), default="active", server_default="active", nullable=False
    )
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "office_id", "cleaning_area_id"],
            ["cleaning_areas.organization_id", "cleaning_areas.office_id", "cleaning_areas.id"],
            name="fk_cleaning_area_assignments_area",
        ),
        ForeignKeyConstraint(
            ["organization_id", "office_id", "roster_assignment_id"],
            ["roster_assignments.organization_id", "roster_assignments.office_id", "roster_assignments.id"],
            name="fk_cleaning_area_assignments_roster",
        ),
        ForeignKeyConstraint(
            ["organization_id", "supervisor_employee_id"],
            ["employees.organization_id", "employees.id"],
            name="fk_cleaning_area_assignments_supervisor",
        ),
        UniqueConstraint(
            "roster_assignment_id", "cleaning_area_id", "occurrence",
            name="uq_cleaning_run",
        ),
        UniqueConstraint(
            "organization_id", "id",
            name="uq_cleaning_area_assignments_org_id",
        ),
        CheckConstraint("planned_end > planned_start", name="ck_cleaning_area_assignments_window"),
        CheckConstraint("sequence >= 0", name="ck_cleaning_area_assignments_sequence"),
        CheckConstraint("status IN ('active','inactive')", name="ck_cleaning_area_assignments_status"),
        Index(
            "ix_cleaning_area_assignments_org_office_status",
            "organization_id", "office_id", "status",
        ),
    )


class CleaningAreaTemplate(Base):
    __tablename__ = "cleaning_area_templates"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(150))
    category: Mapped[str | None] = mapped_column(String(80))
    items: Mapped[list[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CleaningStandardVersion(Base):
    __tablename__ = "cleaning_standard_versions"

    template_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cleaning_area_templates.id"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    items: Mapped[list[dict]] = mapped_column(JSON)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CleaningStandardRollout(Base):
    __tablename__ = "cleaning_standard_rollouts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    office_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offices.id"))
    template_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    version: Mapped[int] = mapped_column(Integer)
    effective_date: Mapped[date] = mapped_column(Date)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(20), default="scheduled", server_default="scheduled")
    plan: Mapped[list[dict]] = mapped_column(JSON)
    baseline: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["template_id", "version"], ["cleaning_standard_versions.template_id", "cleaning_standard_versions.version"],
                             name="fk_cleaning_rollout_version"),
        Index("ix_cleaning_rollout_office_date", "office_id", "effective_date"),
        Index("uq_cleaning_rollout_scheduled", "office_id", "template_id", unique=True,
              postgresql_where=text("status = 'scheduled'")),
    )


class CleaningWeekPattern(Base):
    __tablename__ = "cleaning_week_patterns"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(150))
    items: Mapped[list[dict]] = mapped_column(JSON)
    last_run: Mapped[dict | None] = mapped_column(JSON)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "office_id"], ["offices.organization_id", "offices.id"],
                             name="fk_cleaning_week_patterns_office"),
    )


class CleaningWeekPatternRun(Base):
    __tablename__ = "cleaning_week_pattern_runs"

    pattern_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cleaning_week_patterns.id", ondelete="CASCADE"), primary_key=True)
    week_start: Mapped[date] = mapped_column(Date, primary_key=True)
    result: Mapped[dict] = mapped_column(JSON)


class CleaningPackageMember(Base):
    __tablename__ = "cleaning_package_members"

    assignment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cleaning_area_assignments.id", ondelete="CASCADE"), primary_key=True)
    roster_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roster_assignments.id"), primary_key=True)

    __table_args__ = (Index("ix_cleaning_package_members_roster", "roster_id"),)


class CleaningActivity(Base):
    __tablename__ = "cleaning_activities"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True
    )
    area_assignment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    activity_type: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="submitted", server_default="submitted", nullable=False
    )
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "area_assignment_id"],
            ["cleaning_area_assignments.organization_id", "cleaning_area_assignments.id"],
            name="fk_cleaning_activities_area_assignment",
        ),
        UniqueConstraint(
            "area_assignment_id", "idempotency_key",
            name="uq_cleaning_activities_assignment_idem",
        ),
        CheckConstraint(
            "activity_type IN ('checklist','material','issue','inspection','photo')",
            name="ck_cleaning_activities_type",
        ),
        CheckConstraint(
            "status IN ('submitted','open','acknowledged','resolved')",
            name="ck_cleaning_activities_status",
        ),
        Index(
            "ix_cleaning_activities_org_type_created",
            "organization_id", "activity_type", "created_at",
        ),
    )


class RosterHandover(Base):
    __tablename__ = "roster_handovers"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), index=True, nullable=False)
    post_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("roster_posts.id"), index=True, nullable=False)
    outgoing_assignment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("roster_assignments.id"), index=True, nullable=False)
    incoming_assignment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("roster_assignments.id"), index=True)
    incoming_employee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id"), index=True)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    override_reason: Mapped[str | None] = mapped_column(Text)
    override_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    override_role: Mapped[str | None] = mapped_column(String(50))
    notes: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)

    __table_args__ = (
        CheckConstraint("status IN ('pending','completed','overridden','cancelled')", name="ck_roster_handovers_status"),
    )


class BkoAssignment(Base):
    __tablename__ = "bko_assignments"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), index=True, nullable=False)
    post_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("roster_posts.id"), index=True, nullable=False)
    replaces_employee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id"), index=True)
    replacement_employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id"), index=True, nullable=False)
    shift_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("shifts.id"))
    duty_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    planned_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    planned_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="active", nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)

    __table_args__ = (
        UniqueConstraint("office_id", "idempotency_key", name="uq_bko_assignments_office_idem"),
        CheckConstraint("status IN ('active','cancelled','completed')", name="ck_bko_assignments_status"),
        CheckConstraint("planned_end > planned_start", name="ck_bko_assignments_window"),
    )


class CheckoutOverride(Base):
    __tablename__ = "checkout_overrides"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), index=True, nullable=False)
    attendance_record_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("attendance_records.id"), index=True, nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id"), index=True, nullable=False)
    handover_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("roster_handovers.id"), index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    override_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    override_role: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class BillingRun(Base):
    __tablename__ = "billing_runs"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    office_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), index=True)
    service_line: Mapped[str | None] = mapped_column(String(50))
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    generated_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    rows: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    filters: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_billing_runs_org_idem"),
        CheckConstraint("period_end >= period_start", name="ck_billing_runs_period"),
        CheckConstraint("status IN ('draft','pending_approval','approved','rejected')", name="ck_billing_runs_status"),
        CheckConstraint("service_line IS NULL OR service_line IN ('security','cleaning','manpower','other')", name="ck_billing_runs_service_line"),
    )


class GuardCheckpoint(Base):
    __tablename__ = "guard_checkpoints"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), index=True, nullable=False)
    post_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("roster_posts.id"), index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    qr_token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    nfc_token_hash: Mapped[str | None] = mapped_column(String(128))
    latitude: Mapped[float | None] = mapped_column()
    longitude: Mapped[float | None] = mapped_column()
    geofence_radius_meters: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    field_draft: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    requires_scan_photo: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    verification_method: Mapped[str] = mapped_column(String(20), server_default="qr_gps")
    indoor_reference: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("office_id", "code", name="uq_guard_checkpoints_office_code"),
        CheckConstraint("status IN ('active','inactive','archived')", name="ck_guard_checkpoints_status"),
        CheckConstraint("geofence_radius_meters > 0", name="ck_guard_checkpoints_radius"),
    )


class PatrolRoute(Base):
    __tablename__ = "patrol_routes"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), index=True, nullable=False)
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("office_id", "code", name="uq_patrol_routes_office_code"),
        CheckConstraint("status IN ('draft','active','archived')", name="ck_patrol_routes_status"),
    )


class PatrolRouteCheckpoint(Base):
    __tablename__ = "patrol_route_checkpoints"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), nullable=False)
    route_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("patrol_routes.id", ondelete="CASCADE"), index=True, nullable=False)
    checkpoint_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("guard_checkpoints.id"), index=True, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("route_id", "checkpoint_id", name="uq_patrol_route_checkpoints_route_checkpoint"),
        UniqueConstraint("route_id", "position", name="uq_patrol_route_checkpoints_route_position"),
        CheckConstraint("position >= 0", name="ck_patrol_route_checkpoints_position"),
    )


class PatrolRouteAssignment(Base):
    __tablename__ = "patrol_route_assignments"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), index=True, nullable=False)
    route_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("patrol_routes.id"), index=True, nullable=False)
    employee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id"), index=True)
    shift_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shifts.id"))
    reassignment_history: Mapped[list[dict]] = mapped_column(JSON, default=list, server_default=text("'[]'"))
    roster_assignment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("roster_assignments.id"), nullable=True)
    duty_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    checkpoint_snapshot: Mapped[list[dict]] = mapped_column(JSON, default=list, server_default=text("'[]'"))
    planned_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    planned_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finalized_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("planned_end > planned_start", name="ck_patrol_assignment_window"),
    )


class PatrolRouteSkip(Base):
    __tablename__ = "patrol_route_skips"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), nullable=False)
    route_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("patrol_routes.id"), nullable=False)
    route_assignment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("patrol_route_assignments.id", ondelete="CASCADE"), index=True, nullable=False)
    checkpoint_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("guard_checkpoints.id"), nullable=False)
    reason: Mapped[str] = mapped_column(String(30), default="not_scanned", nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("route_assignment_id", "checkpoint_id", name="uq_patrol_route_skips_assignment_checkpoint"),
        CheckConstraint("reason IN ('not_scanned','access_blocked','safety','other','technical')", name="ck_patrol_route_skips_reason"),
    )


class PatrolScan(Base):
    __tablename__ = "patrol_scans"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), index=True, nullable=False)
    checkpoint_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("guard_checkpoints.id"), index=True, nullable=False)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id"), index=True, nullable=False)
    route_assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("patrol_route_assignments.id", ondelete="SET NULL"), index=True
    )
    scan_method: Mapped[str] = mapped_column(String(20), nullable=False)
    finding_status: Mapped[str] = mapped_column(String(20), nullable=False)
    incident_priority: Mapped[str | None] = mapped_column(String(20))
    incident_status: Mapped[str | None] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(Text)
    photo_storage_backend: Mapped[str | None] = mapped_column(String(20))
    photo_storage_profile_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    photo_storage_key: Mapped[str | None] = mapped_column(String(500))
    photo_expired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    photo_content_type: Mapped[str | None] = mapped_column(String(100))
    photo_byte_size: Mapped[int | None] = mapped_column(Integer)
    photo_sha256: Mapped[str | None] = mapped_column(String(64))
    latitude: Mapped[float | None] = mapped_column()
    longitude: Mapped[float | None] = mapped_column()
    gps_accuracy_meters: Mapped[float | None] = mapped_column()
    distance_meters: Mapped[float | None] = mapped_column()
    verification_status: Mapped[str] = mapped_column(String(20), server_default="gps_verified")
    geofence_status: Mapped[str] = mapped_column(String(30), nullable=False)
    scanned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    server_received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)

    __table_args__ = (
        UniqueConstraint("employee_id", "idempotency_key", name="uq_patrol_scans_employee_idem"),
        CheckConstraint("scan_method IN ('qr','nfc')", name="ck_patrol_scans_method"),
        CheckConstraint("finding_status IN ('normal','anomaly','incident')", name="ck_patrol_scans_finding"),
        CheckConstraint("incident_priority IN ('normal','urgent')", name="ck_patrol_incident_priority"),
        CheckConstraint("incident_status IN ('open','in_progress','resolved')", name="ck_patrol_incident_status"),
    )


class SosEvent(Base):
    __tablename__ = "sos_events"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    office_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="open", nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="critical", nullable=False)
    event_type: Mapped[str] = mapped_column(String(30), default="panic", nullable=False)
    latitude: Mapped[float] = mapped_column(nullable=False)
    longitude: Mapped[float] = mapped_column(nullable=False)
    gps_accuracy_meters: Mapped[float] = mapped_column(nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    triggered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    server_received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)

    __table_args__ = (
        UniqueConstraint("employee_id", "idempotency_key", name="uq_sos_events_employee_idem"),
        CheckConstraint("status IN ('open','acknowledged','responding','on_scene','resolved','cancelled','false_alarm')", name="ck_sos_events_status"),
    )


class CommandNotification(Base):
    __tablename__ = "command_notifications"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    office_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), index=True)
    notification_type: Mapped[str] = mapped_column(String(50), nullable=False)
    priority: Mapped[str] = mapped_column(String(20), default="normal", nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(50))
    resource_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VisitorLog(Base):
    __tablename__ = "visitor_logs"
    vehicle: Mapped[str | None] = mapped_column(String(24))
    badge: Mapped[str | None] = mapped_column(String(24))
    admission: Mapped[str | None] = mapped_column(String(24))

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), index=True, nullable=False)
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("offices.id"), index=True, nullable=False)
    visitor_name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(50))
    company: Mapped[str | None] = mapped_column(String(150))
    purpose: Mapped[str] = mapped_column(String(500), nullable=False)
    host_employee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id"), index=True)
    note: Mapped[str | None] = mapped_column(Text)
    checked_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    checked_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    host_name: Mapped[str | None] = mapped_column(String(150))

    __table_args__ = (
        UniqueConstraint("created_by", "request_id", name="uq_visitor_created_by_request"),
    )



class PatrolWeeklyPattern(Base):
    __tablename__ = "patrol_weekly_patterns"

    office_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offices.id", ondelete="CASCADE"), primary_key=True)
    shift_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shifts.id", ondelete="CASCADE"), primary_key=True)
    rounds: Mapped[list[dict]] = mapped_column(JSON, nullable=False)


class PatrolWeeklyPatternRevision(Base):
    __tablename__ = "patrol_weekly_pattern_revisions"
    __table_args__ = (Index("ix_patrol_pattern_revision_scope", "office_id", "shift_id", "effective_from"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    office_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offices.id", ondelete="CASCADE"))
    shift_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shifts.id", ondelete="CASCADE"))
    effective_from: Mapped[date] = mapped_column(Date)
    rounds: Mapped[list[dict]] = mapped_column(JSON)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReportOvertimeRequest(Base):
    work_snapshot: Mapped[dict | None] = mapped_column(JSON)
    pic_review: Mapped[dict | None] = mapped_column(JSON)
    __tablename__ = "report_overtime_requests"
    verified_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    record_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attendance_records.id"), primary_key=True)
    requested_minutes: Mapped[int] = mapped_column(Integer)
    approved_minutes: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("verified_by IS NULL OR (verified_by <> requested_by AND verified_by <> decided_by AND verified_at IS NOT NULL)",
                        name="ck_ot_independent_verifier"),
        CheckConstraint("requested_minutes > 0 AND (approved_minutes IS NULL OR approved_minutes BETWEEN 0 AND requested_minutes)", name="ck_report_ot_minutes"),
        CheckConstraint("status IN ('pending','approved','rejected')", name="ck_report_ot_status"),
    )


class ReportEdition(Base):
    __tablename__ = "report_editions"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    office_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offices.id"), index=True)
    start: Mapped[date] = mapped_column(Date)
    end: Mapped[date] = mapped_column(Date)
    payroll: Mapped[bool] = mapped_column(Boolean)
    revision: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(20))
    history: Mapped[list] = mapped_column(JSON)
    snapshot: Mapped[dict] = mapped_column(JSON, deferred=True)
    __table_args__ = (
        UniqueConstraint("office_id", "start", "end", "payroll", "revision", name="uq_report_revision"),
        CheckConstraint('"end" >= start AND revision > 0', name="report_period"),
    )


class ReportFile(Base):
    __tablename__ = "report_files"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    personnel_options: Mapped[dict | None] = mapped_column(JSON)
    office_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("offices.id"))
    requester: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    edition_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("report_editions.id"))
    start: Mapped[date] = mapped_column(Date)
    end: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(8))
    state: Mapped[str] = mapped_column(String(20), index=True)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    source_state: Mapped[str | None] = mapped_column(String(20))
    employee_scope: Mapped[list] = mapped_column(JSON, default=list, deferred=True)


class DeviceChallenge(Base):
    __tablename__ = "device_challenges"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    digest: Mapped[str] = mapped_column(String(64))
    verification_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"]),
    )


class DeviceReplacement(Base):
    __tablename__ = "device_replacements"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    prior_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    prior_state: Mapped[str] = mapped_column(String(16))
    token_version: Mapped[int] = mapped_column(Integer)
    fingerprint: Mapped[str] = mapped_column(String(64))
    installation_hash: Mapped[str] = mapped_column(String(64))
    verification_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("biometric_verification_attempts.id"))
    kind: Mapped[str] = mapped_column(String(16))
    state: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str | None] = mapped_column(Text)
    redeemed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"]),
        ForeignKeyConstraint(["organization_id", "employee_id"], ["employees.organization_id", "employees.id"]),
        ForeignKeyConstraint(["user_id", "prior_id"], ["personal_bindings.user_id", "personal_bindings.id"]),
        CheckConstraint("kind IN ('transfer','recovery') AND state IN ('pending','approved','denied','cancelled','redeemed')"),
        CheckConstraint("kind != 'recovery' OR decided_by IS NULL OR decided_by != user_id"),
        Index("ix_device_replacement_owner", "organization_id", "user_id", "created_at"),
    )


class SecurityProfile(Base):
    __tablename__ = "security_profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    credential_origin: Mapped[str | None] = mapped_column(String(300))
    additional_keys: Mapped[dict | None] = mapped_column(JSON)
    enrollment_origin: Mapped[str | None] = mapped_column(String(300))
    totp_seed: Mapped[bytes | None] = mapped_column(LargeBinary)
    totp_counter: Mapped[int | None] = mapped_column(BigInteger)
    recovery_hashes: Mapped[list | None] = mapped_column(JSON)
    verified_email: Mapped[str] = mapped_column(String(254))
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    enrollment_hash: Mapped[str | None] = mapped_column(String(64))
    enrollment_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    credential: Mapped[bytes | None] = mapped_column(LargeBinary)
    credential_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    registered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"]),
    )


class WebChallenge(Base):
    __tablename__ = "web_challenges"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    scope: Mapped[str] = mapped_column(String(64))
    state: Mapped[dict] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"]),
    )


class WebBrowser(Base):
    __tablename__ = "web_browsers"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    browser_hash: Mapped[str] = mapped_column(String(64))
    label: Mapped[str | None] = mapped_column(String(64))
    trusted_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"]),
        UniqueConstraint("user_id", "browser_hash", name="uq_web_browser_hash"),
        UniqueConstraint("user_id", "id"),
    )


class DeviceNotice(Base):
    __tablename__ = "device_notices"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    action: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"]),
        UniqueConstraint("event_id", "user_id", "action"),
    )


class ApkRiskEvent(Base):
    __tablename__ = "apk_risk_events"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    operation: Mapped[str] = mapped_column(String(32))
    verdict: Mapped[str] = mapped_column(String(16))
    reasons: Mapped[list[str]] = mapped_column(JSON)
    blocked: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"]),
    )


class AttendancePolicyVersion(Base):
    """Append-only policy definitions. Legacy policy IDs identify migrated series."""
    __tablename__ = "attendance_policy_versions"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    office_id: Mapped[uuid.UUID | None]
    position_id: Mapped[uuid.UUID | None]
    series_id: Mapped[uuid.UUID]
    version: Mapped[int]
    code: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(150))
    effective_from: Mapped[date]
    effective_until: Mapped[date | None]
    status: Mapped[str] = mapped_column(String(20))
    approval_status: Mapped[str] = mapped_column(String(20), default="not_submitted")
    workflow: Mapped[dict | None] = mapped_column(JSON)
    legacy: Mapped[bool] = mapped_column(default=False)
    needs_review: Mapped[bool] = mapped_column(default=False)
    rules: Mapped[dict] = mapped_column(JSON)
    description: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("organization_id", "series_id", "version", name="uq_policy_series_version"),
        Index("ix_policy_version_scope", "organization_id", "office_id", "position_id"),
        ForeignKeyConstraint(["organization_id", "office_id"], ["offices.organization_id", "offices.id"]),
        ForeignKeyConstraint(["organization_id", "position_id"], ["positions.organization_id", "positions.id"]),
        CheckConstraint("position_id IS NULL OR office_id IS NOT NULL", name="ck_policy_position_scope"),
        CheckConstraint("version > 0", name="ck_policy_version_number"),
        CheckConstraint("effective_until >= effective_from", name="ck_policy_version_dates"),
        CheckConstraint("legacy OR office_id IS NOT NULL OR effective_until IS NULL OR status = 'active'",
                        name="ck_policy_base_end"),
        CheckConstraint("status IN ('draft','active','inactive','archived')", name="ck_policy_version_status"),
        CheckConstraint("approval_status IN ('not_submitted','pending','approved','rejected','cancelled')",
                        name="ck_policy_version_approval"),
    )


class MobilePush(Base):
    __tablename__ = "mobile_push"
    binding_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("personal_bindings.id", ondelete="CASCADE"), primary_key=True
    )
    family_id: Mapped[uuid.UUID]
    token_digest: Mapped[str] = mapped_column(String(64), unique=True)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PolicyNotice(Base):
    push_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __tablename__ = "policy_notices"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    event: Mapped[str] = mapped_column(String(120))
    message: Mapped[str] = mapped_column(Text)
    email_pending: Mapped[bool]
    push_pending: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("organization_id", "user_id", "event", name="uq_policy_notice"),)


class OfflineGrant(Base):
    __tablename__ = "attendance_offline_grants"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attendance_sessions.id", ondelete="CASCADE"), unique=True)
    binding_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("personal_bindings.id"))
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("roster_assignments.id"))
    workday: Mapped[date] = mapped_column(Date)
    policy: Mapped[dict] = mapped_column(JSON)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    capture_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    digest: Mapped[str | None] = mapped_column(String(64))


class DriverPlacement(Base):
    __tablename__ = "driver_placements"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"), index=True)
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("client_companies.id"))
    contract_ids: Mapped[list] = mapped_column(JSON)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    reserve: Mapped[bool] = mapped_column(Boolean, default=False)
    terms: Mapped[dict] = mapped_column(JSON, default=dict)
    approved_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ExcludeConstraint(
            ("employee_id", "="),
            (text("daterange(start_date, end_date, '[]')"), "&&"),
            using="gist", name="ex_driver_placement_no_overlap",
        ),
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="ck_driver_placement_dates"),
    )


class DriverTransfer(Base):
    __tablename__ = "driver_transfers"
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    effective_date: Mapped[date] = mapped_column(Date)
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DriverVehicle(Base):
    __tablename__ = "driver_vehicles"
    __table_args__ = (
        UniqueConstraint("organization_id", "plate", name="uq_driver_vehicle_plate"),
        CheckConstraint("status IN ('active','maintenance','inactive','temporary')", name="ck_driver_vehicle_status"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    plate: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    office_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("offices.id"))
    client_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("client_companies.id"))
    details: Mapped[dict] = mapped_column(JSON)
    odometer: Mapped[int | None] = mapped_column(Integer)
    photo: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    version: Mapped[int] = mapped_column(default=1)


class DriverLicense(Base):
    __tablename__ = "driver_licenses"
    renewal: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    category: Mapped[str] = mapped_column(String(60))
    license_class: Mapped[str] = mapped_column(String(24))
    expires_on: Mapped[date] = mapped_column(Date)
    document: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    version: Mapped[int] = mapped_column(default=1)


class DriverDuty(Base):
    """One unscheduled duty per successful Driver attendance entry."""
    __tablename__ = "driver_duties"
    attendance_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attendance_records.id"), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"))
    office_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offices.id"))
    workday: Mapped[date] = mapped_column(Date)
    work_mode: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DriverOrder(Base):
    __tablename__ = "driver_orders"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"), index=True)
    office_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offices.id"))
    contract_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("client_service_contracts.id"))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    route: Mapped[dict] = mapped_column(JSON)
    history: Mapped[list] = mapped_column(JSON, default=list)


class DriverTrip(Base):
    __tablename__ = "driver_trips"
    review: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"))
    attendance_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attendance_records.id"), index=True)
    office_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offices.id"))
    contract_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("client_service_contracts.id"))
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("driver_vehicles.id"))
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("driver_orders.id"), unique=True)
    previous_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("driver_trips.id"), unique=True)
    route: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    start_km: Mapped[int]
    end_km: Mapped[int | None]
    events: Mapped[list] = mapped_column(JSON)
    flags: Mapped[list] = mapped_column(JSON)
    start_photo: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    end_photo: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    signature: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)

    __table_args__ = (
        Index("uq_open_driver_trip", "employee_id", unique=True, postgresql_where=text("ended_at IS NULL")),
        Index("uq_open_vehicle_trip", "vehicle_id", unique=True, postgresql_where=text("ended_at IS NULL")),
        CheckConstraint("start_km >= 0 AND end_km >= start_km", name="ck_driver_trip_km"),
        CheckConstraint("(status IN ('driving','waiting') AND ended_at IS NULL) OR "
                        "(status IN ('completed','interrupted') AND ended_at IS NOT NULL)",
                        name="ck_driver_trip_state"),
    )


class DriverCorrection(Base):
    __tablename__ = "driver_corrections"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trip_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("driver_trips.id"))
    submitted_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reason: Mapped[str] = mapped_column(String(500))
    proposed: Mapped[dict] = mapped_column(JSON)
    proof: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    decision: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    __table_args__ = (Index("uq_pending_driver_correction", "trip_id", unique=True,
                            postgresql_where=text("decision IS NULL")),)


class DriverPermit(Base):
    __tablename__ = "driver_permits"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"), index=True)
    attendance_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attendance_records.id"))
    binding_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("personal_bindings.id"))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    terms: Mapped[dict] = mapped_column(JSON)
    events: Mapped[list] = mapped_column(JSON, default=list)
    digests: Mapped[list] = mapped_column(JSON, default=list)
    start_photo: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    state: Mapped[str] = mapped_column(String(16), default="issued")
    __table_args__ = (
        Index("uq_driver_permit_live", "attendance_id", "binding_id", unique=True,
              postgresql_where=text("state = 'issued'")),
    )


class DriverAlert(Base):
    __tablename__ = "driver_alerts"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"))
    office_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offices.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    details: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default="open")
    history: Mapped[list] = mapped_column(JSON, default=list)


class DriverDocumentArchive(Base):
    __tablename__ = "driver_document_archive"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    subject_id: Mapped[uuid.UUID]
    version: Mapped[int]
    archived_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    document: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    __table_args__ = (
        UniqueConstraint("organization_id", "kind", "subject_id", "version", name="uq_driver_archived_version"),
    )


class DriverFile(Base):
    __tablename__ = "driver_files"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    contract_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("client_service_contracts.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    state: Mapped[str] = mapped_column(String(24))
    data: Mapped[dict] = mapped_column(JSON)
    history: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PhotoReview(Base):
    signature_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    __tablename__ = "photo_reviews"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id"))
    assignment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roster_assignments.id"))
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attendance_sessions.id"), unique=True)
    proof_id: Mapped[str] = mapped_column(String(100))
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(24), default="supervisor")
    note: Mapped[str | None] = mapped_column(String(500))
    record_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("attendance_records.id"))
    __table_args__ = (UniqueConstraint("organization_id", "employee_id", "proof_id", name="uq_photo_review_owner"),)


class PhotoExport(Base):
    __tablename__ = "photo_exports"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    requester: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    office_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offices.id"))
    edition_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("report_editions.id"))
    options: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(24), index=True)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    heartbeat: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    progress: Mapped[int] = mapped_column(Integer, default=0)
    parts: Mapped[list] = mapped_column(JSON, default=list)
    failures: Mapped[list] = mapped_column(JSON, default=list)
    downloads: Mapped[list] = mapped_column(JSON, default=list)


class PhotoBackup(Base):
    __tablename__ = "photo_backups"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    requester: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    options: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(24), index=True)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    heartbeat: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    progress: Mapped[int] = mapped_column(Integer, default=0)
    parts: Mapped[list] = mapped_column(JSON, default=list)
    failures: Mapped[list] = mapped_column(JSON, default=list)
    cursor_index: Mapped[int] = mapped_column(Integer, default=0)
    pending: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class CriticalApproval(Base):
    __tablename__ = "critical_approvals"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    requester: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reviewer: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(64))
    target: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String(64))
    reviewer_version: Mapped[str | None] = mapped_column(String(64))
    global_only: Mapped[bool] = mapped_column(Boolean)
    state: Mapped[str] = mapped_column(String(16))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("requester <> reviewer", name="ck_independent_reviewer"),
        Index("uq_active_approval", "organization_id", "requester", "action", "target", unique=True,
              postgresql_where=text("state IN ('pending','approved')")),
    )


class PrivacyCase(Base):
    __tablename__ = "privacy_cases"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "employee_id"], ["employees.organization_id", "employees.id"]),
        UniqueConstraint("organization_id", "reference"),
        Index("ix_privacy_subject", "organization_id", "employee_id", "kind", "state"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID]
    employee_id: Mapped[uuid.UUID]
    subject_user: Mapped[uuid.UUID | None]
    creator: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reviewer: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    reference: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(16))
    state: Mapped[str] = mapped_column(String(16))
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EmploymentHistory(Base):
    __tablename__ = "employment_history"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "employee_id"], ["employees.organization_id", "employees.id"]),
        Index("ix_history_employee", "organization_id", "employee_id", "id"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    organization_id: Mapped[uuid.UUID]
    employee_id: Mapped[uuid.UUID]
    period: Mapped[int]
    employment_status: Mapped[str] = mapped_column(String(30))
    hire_date: Mapped[date | None]
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    source: Mapped[str] = mapped_column(String(12))


class PlacementChange(Base):
    __tablename__ = "placement_changes"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "employee_id"], ["employees.organization_id", "employees.id"]),
        ForeignKeyConstraint(["organization_id", "target_id"], ["offices.organization_id", "offices.id"]),
        Index("ix_placement_history", "organization_id", "employee_id", "effective_at"),
        Index("ix_placement_due", "state", "effective_at"),
        Index("uq_pending_placement", "employee_id", unique=True, postgresql_where=text("state = 'scheduled'")),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID]
    employee_id: Mapped[uuid.UUID]
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    target_id: Mapped[uuid.UUID | None]
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    state: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(16))
    locations: Mapped[list] = mapped_column(JSON)
    impact: Mapped[dict] = mapped_column(JSON, default=dict)


class EmploymentExit(Base):
    __tablename__ = "employment_exits"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(16))
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "employee_id"], ["employees.organization_id", "employees.id"]),
        Index("uq_scheduled_exit", "employee_id", unique=True, postgresql_where=text("state='scheduled'")),
        Index("ix_due_exit", "state", "effective_at"),
    )


class AccessReport(Base):
    __tablename__ = "access_reports"
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    findings: Mapped[list] = mapped_column(JSON)


class EmployeeQualification(Base):
    __tablename__ = "employee_qualifications"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID]
    employee_id: Mapped[uuid.UUID]
    code: Mapped[str] = mapped_column(String(60))
    valid_from: Mapped[date]
    expires_on: Mapped[date | None]
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "employee_id"], ["employees.organization_id", "employees.id"]),
        CheckConstraint("expires_on IS NULL OR expires_on >= valid_from", name="ck_qualification_period"),
        CheckConstraint("code <> 'SIM'", name="ck_qualification_license_source"),
        Index("ix_employee_qualifications_lookup", "organization_id", "employee_id", "code"),
    )


class QualificationRule(Base):
    __tablename__ = "qualification_rules"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    service_line: Mapped[str] = mapped_column(String(32))
    office_id: Mapped[uuid.UUID | None]
    post_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("roster_posts.id"))
    code: Mapped[str] = mapped_column(String(60))
    mandatory: Mapped[bool]
    reminders: Mapped[list[int]] = mapped_column(JSON)
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "office_id"], ["offices.organization_id", "offices.id"]),
        CheckConstraint("post_id IS NULL OR office_id IS NOT NULL", name="ck_qualification_post_site"),
        Index("uq_qualification_scope", "organization_id", "service_line", "code", "office_id", "post_id",
              unique=True, postgresql_nulls_not_distinct=True),
    )


class DashboardSetting(Base):
    __tablename__ = "dashboard_settings"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer)
    options: Mapped[dict] = mapped_column(JSON)


class SiteDelegation(Base):
    __tablename__ = "site_delegations"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    office_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offices.id"))
    sender: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    recipient: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reviewer: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    starts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(300))
    revoked: Mapped[bool] = mapped_column(default=False)


class MobileRevision(Base):
    __tablename__ = "mobile_revisions"
    version: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    scope: Mapped[str] = mapped_column(String(120), index=True)
    settings: Mapped[dict] = mapped_column(JSON)
    reason: Mapped[str] = mapped_column(String(500))
    actor: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    restored_from: Mapped[int | None] = mapped_column(BigInteger)
    activated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())


class SupportTicket(Base):
    __tablename__ = "support_tickets"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    reporter: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    owner: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    category: Mapped[str] = mapped_column(String(32))
    app_version: Mapped[str | None] = mapped_column(String(40))
    priority: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(16))
    revision: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        Index("ix_support_queue", "organization_id", "updated_at"),
        CheckConstraint("status IN ('new','assigned','processing','waiting','resolved','reopened')", name="support_status"),
    )


class SupportEvent(Base):
    __tablename__ = "support_events"
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    ticket_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    fingerprint: Mapped[str] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    priority: Mapped[str] = mapped_column(String(12))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "ticket_id"], ["support_tickets.organization_id", "support_tickets.id"]),
        UniqueConstraint("organization_id", "actor", "request_id"),
    )


class AttendanceEmergencyPolicy(Base):
    __tablename__ = "attendance_emergency_policies"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    office_id: Mapped[uuid.UUID]
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    extra_minutes: Mapped[int]
    reason: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    submitted_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(12))
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "office_id"], ["offices.organization_id", "offices.id"]),
        CheckConstraint("extra_minutes BETWEEN 1 AND 120"),
        CheckConstraint("ends_at > starts_at AND ends_at <= starts_at + interval '24 hours'"),
        CheckConstraint("status IN ('pending','approved','rejected')"),
        CheckConstraint("(status='pending' AND decided_by IS NULL AND decided_at IS NULL) OR "
                        "(status<>'pending' AND decided_by IS NOT NULL AND decided_at IS NOT NULL AND decided_by<>submitted_by)"),
        ExcludeConstraint(("office_id", "="), (text("tstzrange(starts_at, ends_at, '[)')"), "&&"),
                          where=text("status='approved'"), using="gist", name="ex_emergency_policy_overlap"),
        Index("ix_emergency_policy_site", "organization_id", "office_id", "ends_at"),
    )


class AttendanceClarification(Base):
    __tablename__ = "attendance_clarifications"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    office_id: Mapped[uuid.UUID]
    employee_id: Mapped[uuid.UUID]
    submitted_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    request_id: Mapped[uuid.UUID]
    assignment_id: Mapped[uuid.UUID | None]
    record_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("attendance_records.id"))
    duty_date: Mapped[date]
    category: Mapped[str] = mapped_column(String(24))
    reason: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24))
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    edition_ids: Mapped[list] = mapped_column(JSON)
    history: Mapped[list] = mapped_column(JSON)
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "employee_id"], ["employees.organization_id", "employees.id"]),
        ForeignKeyConstraint(["organization_id", "office_id"], ["offices.organization_id", "offices.id"]),
        ForeignKeyConstraint(["organization_id", "office_id", "assignment_id"],
                             ["roster_assignments.organization_id", "roster_assignments.office_id", "roster_assignments.id"]),
        UniqueConstraint("employee_id", "request_id", name="uq_clarification_request"),
        Index("ix_clarification_period", "organization_id", "office_id", "status", "duty_date"),
        CheckConstraint("assignment_id IS NOT NULL OR record_id IS NOT NULL"),
        CheckConstraint("category IN ('absence','hours','assignment','missing_evidence','rejection')"),
        CheckConstraint("status IN ('pending','revision_requested','approved','rejected')"),
    )


class OperationCase(Base):
    __tablename__ = "operations_cases"

    policy: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'"))

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    service_line: Mapped[str] = mapped_column(String(20))
    duty_date: Mapped[date] = mapped_column(Date)
    shift_key: Mapped[str] = mapped_column(String(64))
    shortage: Mapped[int] = mapped_column(Integer)
    priority: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    level: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer)
    history: Mapped[list[dict]] = mapped_column(JSONB)

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "office_id"], ["offices.organization_id", "offices.id"]),
        UniqueConstraint("office_id", "service_line", "duty_date", "shift_key", name="uq_operations_case"),
        CheckConstraint("status IN ('new','accepted','working','verification','closed')"),
        CheckConstraint("shortage > 0 AND level BETWEEN 0 AND 3"),
        Index("ix_operations_due", "due_at", postgresql_where=text("due_at IS NOT NULL")),
        Index("ix_operations_scope", "organization_id", "office_id", "status"),
    )


class OperationCasePolicy(Base):
    __tablename__ = "operations_case_policies"

    office_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    settings: Mapped[dict] = mapped_column(JSONB)
    revision: Mapped[int] = mapped_column(Integer)

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "office_id"], ["offices.organization_id", "offices.id"]),
    )
