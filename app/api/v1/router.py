from fastapi import APIRouter
from app.api.v1 import auth, admin, config
from app.api.v1.endpoints import (
    organizations, offices, departments, positions, employees,
    employee_accounts, employee_imports, audit, saved_views, search, device_bindings, device_management, web_security,
)
from app.phase6.api import router as phase6_router
from app.client_portal.api import router as client_portal_router
from app.billing.api import router as billing_router
from app.guard.api import router as guard_router
from app.cleaning.api import router as cleaning_router
from app.attendance.api import router as attendance_router
from app.roster.api import router as roster_router
from app.biometrics.api import router as biometrics_router
from app.leave.api import router as leave_router
from app.announcements.api import router as announcements_router
from app.site_clients.api import router as site_clients_router
from app.self_service.api import router as self_service_router
from app.schedules.matrix_api import router as shift_matrix_router
from app.schedules.shifts_api import router as shifts_router
from app.sync.api import router as sync_router
from app.attendance.policies_api import router as attendance_policies_router

api_router = APIRouter()
api_router.include_router(config.router)
api_router.include_router(auth.router)
api_router.include_router(admin.router)
api_router.include_router(organizations.router)
api_router.include_router(offices.router)
api_router.include_router(departments.router)
api_router.include_router(positions.router)
api_router.include_router(employee_imports.router)
api_router.include_router(employee_accounts.bulk_router)
api_router.include_router(employee_accounts.router)
api_router.include_router(self_service_router)
api_router.include_router(leave_router)
api_router.include_router(announcements_router)
api_router.include_router(site_clients_router)
api_router.include_router(employees.router)
api_router.include_router(audit.router)
api_router.include_router(saved_views.router)
api_router.include_router(search.router)
api_router.include_router(device_bindings.router)
api_router.include_router(device_management.router)
api_router.include_router(web_security.router)
api_router.include_router(client_portal_router)
api_router.include_router(billing_router)
api_router.include_router(guard_router)
api_router.include_router(cleaning_router)
api_router.include_router(phase6_router)
api_router.include_router(attendance_router)
api_router.include_router(roster_router)
api_router.include_router(shifts_router)
api_router.include_router(sync_router)
api_router.include_router(attendance_policies_router)
api_router.include_router(shift_matrix_router)
api_router.include_router(biometrics_router)
