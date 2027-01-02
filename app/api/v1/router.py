from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.core.release_features import gate

from app.announcements.api import router as announcements_router
from app.api.v1 import admin, auth, config
from app.api.v1.endpoints import (
    audit,
    departments,
    device_bindings,
    device_management,
    employee_accounts,
    employee_imports,
    employees,
    employment,
    mobile_config,
    offices,
    organizations,
    photo_archive,
    photo_policy,
    photo_privacy,
    photo_reviews,
    placements,
    positions,
    privacy,
    qualifications,
    saved_views,
    search,
    support,
    user_mfa,
    web_security,
    workspace,
)
from app.api.v1.endpoints.mobile_push import router as mobile_push_router
from app.attendance.api import router as attendance_router
from app.attendance.bulk_review import router as bulk_review_router
from app.attendance.clarification_api import router as clarification_api_router
from app.attendance.emergency_policy_api import router as emergency_policy_router
from app.attendance.exception_patterns import router as exception_patterns_router
from app.attendance.policies_api import router as attendance_policies_router
from app.attendance.time_correction_api import router as time_correction_api_router
from app.billing.api import router as billing_router
from app.biometrics.api import router as biometrics_router
from app.cleaning.api import router as cleaning_router
from app.client_portal.api import router as client_portal_router
from app.client_portal.pic import router as pic_router
from app.site_clients.renewals import router as renewal_router
from app.driver.api import router as driver_router
from app.guard.api import router as guard_router
from app.guard.security_api import router as security_services_router
from app.leave.api import router as leave_router
from app.phase6.api import router as phase6_router
from app.phase6.operations_cases import router as operations_cases_router
from app.phase6.operations_notify import router as operations_notify_router
from app.phase6.service_access import router as service_dashboard_router
from app.phase6.period_closing import router as period_closing_router
from app.phase6.site_performance import router as performance_router
from app.phase6.service_complaints import router as service_complaints_router
from app.phase6.shift_digest import router as shift_digest_router
from app.roster.api import router as roster_router
from app.roster.bko_api import router as bko_requests_router
from app.roster.relief_api import router as relief_router
from app.schedules.matrix_api import router as shift_matrix_router
from app.schedules.matrix_batch_api import router as matrix_batch_api_router
from app.schedules.response_api import router as shift_response_router
from app.schedules.rotation_api import router as rotation_api_router
from app.schedules.shifts_api import router as shifts_router
from app.schedules.simulation_api import router as simulation_api_router
from app.schedules.swap_api import router as shift_swap_router
from app.self_service.api import router as self_service_router
from app.site_clients.api import router as site_clients_router
from app.site_clients.terms import router as contract_terms_router
from app.sync.api import router as sync_router

api_router = APIRouter()
api_router.include_router(mobile_push_router)
api_router.include_router(config.router)
api_router.include_router(auth.router)
api_router.include_router(admin.router)
api_router.include_router(organizations.router)
api_router.include_router(offices.router)
api_router.include_router(departments.router)
api_router.include_router(positions.router)
api_router.include_router(photo_policy.router)
api_router.include_router(photo_reviews.router)
api_router.include_router(photo_archive.router)
api_router.include_router(photo_privacy.router)
api_router.include_router(privacy.router)
api_router.include_router(employee_imports.router)
api_router.include_router(employee_accounts.bulk_router)
api_router.include_router(employee_accounts.router)
api_router.include_router(self_service_router)
api_router.include_router(leave_router)
api_router.include_router(announcements_router)
api_router.include_router(contract_terms_router)
api_router.include_router(site_clients_router)
api_router.include_router(employees.router)
api_router.include_router(workspace.router)
api_router.include_router(placements.router)
api_router.include_router(employment.router)
api_router.include_router(qualifications.router)
api_router.include_router(audit.router)
api_router.include_router(saved_views.router)
api_router.include_router(search.router)
api_router.include_router(device_bindings.router)
api_router.include_router(device_management.router)
api_router.include_router(web_security.router)
api_router.include_router(user_mfa.router)
api_router.include_router(pic_router, dependencies=[Depends(gate("client_portal"))])
api_router.include_router(renewal_router)
api_router.include_router(client_portal_router, dependencies=[Depends(gate("client_portal"))])
api_router.include_router(billing_router, dependencies=[Depends(gate("billing"))])
api_router.include_router(security_services_router)
api_router.include_router(guard_router)
api_router.include_router(cleaning_router)
api_router.include_router(driver_router)
api_router.include_router(phase6_router)
api_router.include_router(operations_notify_router)
api_router.include_router(operations_cases_router)
api_router.include_router(shift_digest_router)
api_router.include_router(service_complaints_router)
api_router.include_router(period_closing_router)
api_router.include_router(performance_router)
api_router.include_router(service_dashboard_router)
api_router.include_router(attendance_router)
api_router.include_router(clarification_api_router)
api_router.include_router(bulk_review_router)
api_router.include_router(time_correction_api_router)
api_router.include_router(exception_patterns_router)
api_router.include_router(emergency_policy_router)
api_router.include_router(roster_router)
api_router.include_router(shifts_router)
api_router.include_router(sync_router)
api_router.include_router(attendance_policies_router)
api_router.include_router(shift_matrix_router)
api_router.include_router(relief_router, dependencies=[Depends(gate("roster"))])
api_router.include_router(bko_requests_router, dependencies=[Depends(gate("roster"))])
api_router.include_router(shift_swap_router)
api_router.include_router(shift_response_router)
api_router.include_router(simulation_api_router)
api_router.include_router(rotation_api_router)
api_router.include_router(matrix_batch_api_router)
api_router.include_router(biometrics_router)

api_router.include_router(mobile_config.router)
api_router.include_router(support.router)


if get_settings().app_env in {"staging", "test"}:
    from app.api.v1.endpoints.pilot_window import router as pilot_router

    api_router.include_router(pilot_router)
