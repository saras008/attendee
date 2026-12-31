# Inventaris teknis tiket 28

[Hasil dan batas audit](baseline.md) · [Cakupan per tiket](progress.md)

## Rute layar

Sebanyak 23 deklarasi path di [mobile/lib/app/router/app_router.dart](../../mobile/lib/app/router/app_router.dart). Tab dan navigasi langsung seperti Driver di [mobile/lib/app/shell/app_shell.dart](../../mobile/lib/app/shell/app_shell.dart) tidak selalu memiliki path sendiri.

`/` · `/evidence-capture` · `/biometric-verification` · `/attendance` · `/attendance/check-in` · `/attendance/check-out` · `/attendance/handover-checkout` · `/attendance/history` · `/attendance/sync` · `/attendance/review` · `/sos` · `/cleaning` · `/cleaning/team` · `/cleaning/checklist` · `/cleaning/issues/new` · `/cleaning/daily-report` · `/announcements` · `/notifications` · `/visitors` · `/patrol` · `/patrol/incidents` · `/patrol/incident` · `/patrol/team-status`

## Kontrak jaringan

Pemindaian statis mengikuti include_router dari [app/api/v1/router.py](../../app/api/v1/router.py) dan deklarasi APIRouter literal, tanpa mengimpor aplikasi. Prefiks bawaan /api/v1 dari [app/core/config.py](../../app/core/config.py) dipasang di [app/main.py](../../app/main.py). Router database yang dipasang terpisah tidak masuk hitungan. Parameter dinormalisasi ke {} dan slash akhir diabaikan.

Dari 340 pola path backend, 86 cocok dengan 87 deklarasi [mobile/lib/core/network/api_endpoints.dart](../../mobile/lib/core/network/api_endpoints.dart). Ada 75 nama dengan referensi langsung di mobile/lib. Kolom metode menunjukkan metode server, bukan verifikasi bahwa seluruh klien memakai verb, payload, izin atau urutan route yang benar. Angka pada nama berkas server adalah nomor baris dekorator.

| Simbol Dart | Path | Metode dan sumber server | Contoh referensi klien |
|---|---|---|---|
| authLogin | `/auth/login` | [POST auth.py L85](../../app/api/v1/auth.py#L85) | [mobile/lib/features/auth/data/auth_remote_data_source.dart](../../mobile/lib/features/auth/data/auth_remote_data_source.dart) |
| deviceReplacement | `/auth/device-replacement` | [POST auth.py L66](../../app/api/v1/auth.py#L66) | [mobile/lib/features/auth/data/auth_remote_data_source.dart](../../mobile/lib/features/auth/data/auth_remote_data_source.dart) |
| myDevice | `/devices/me` | [GET device_management.py L63](../../app/api/v1/endpoints/device_management.py#L63) | [mobile/lib/features/profile/data/repositories/device_access_repository.dart](../../mobile/lib/features/profile/data/repositories/device_access_repository.dart) |
| deviceDirectory | `/admin/devices` | [GET device_management.py L153](../../app/api/v1/endpoints/device_management.py#L153) | [mobile/lib/features/profile/data/repositories/device_access_repository.dart](../../mobile/lib/features/profile/data/repositories/device_access_repository.dart) |
| transfer | `/devices/registrations/{}/transfer` | [POST device_management.py L76](../../app/api/v1/endpoints/device_management.py#L76) | [mobile/lib/features/profile/data/repositories/device_access_repository.dart](../../mobile/lib/features/profile/data/repositories/device_access_repository.dart) |
| deviceDecision | `/admin/device-requests/{}/decision` | [POST device_management.py L126](../../app/api/v1/endpoints/device_management.py#L126) | [mobile/lib/features/profile/data/repositories/device_access_repository.dart](../../mobile/lib/features/profile/data/repositories/device_access_repository.dart) |
| deviceLogin | `/auth/device-login` | [POST auth.py L73](../../app/api/v1/auth.py#L73) | [mobile/lib/features/auth/data/auth_remote_data_source.dart](../../mobile/lib/features/auth/data/auth_remote_data_source.dart) |
| authRefresh | `/auth/refresh` | [POST auth.py L122](../../app/api/v1/auth.py#L122) | [mobile/lib/features/auth/data/auth_remote_data_source.dart](../../mobile/lib/features/auth/data/auth_remote_data_source.dart) |
| authLogout | `/auth/logout` | [POST auth.py L205](../../app/api/v1/auth.py#L205) | [mobile/lib/features/auth/data/auth_remote_data_source.dart](../../mobile/lib/features/auth/data/auth_remote_data_source.dart) |
| authMe | `/auth/me` | [GET auth.py L217](../../app/api/v1/auth.py#L217) | [mobile/lib/features/auth/data/auth_remote_data_source.dart](../../mobile/lib/features/auth/data/auth_remote_data_source.dart) |
| authPermissions | `/auth/permissions` | [GET api.py L64](../../app/phase6/api.py#L64) | [mobile/lib/features/auth/data/auth_remote_data_source.dart](../../mobile/lib/features/auth/data/auth_remote_data_source.dart) |
| configFlags | `/config/flags` | [GET config.py L20](../../app/api/v1/config.py#L20) | [mobile/lib/core/config/feature_flags.dart](../../mobile/lib/core/config/feature_flags.dart) |
| employees | `/employees` | [POST employees.py L23](../../app/api/v1/endpoints/employees.py#L23), [GET employees.py L37](../../app/api/v1/endpoints/employees.py#L37) | [mobile/lib/features/roster/data/roster_repository.dart](../../mobile/lib/features/roster/data/roster_repository.dart) |
| teamScheduleOffices | `/shift-matrix/offices` | [GET matrix_api.py L27](../../app/schedules/matrix_api.py#L27) | [mobile/lib/features/team_schedule/data/team_schedule_repository.dart](../../mobile/lib/features/team_schedule/data/team_schedule_repository.dart) |
| teamScheduleToday | `/shift-matrix/team/today` | [GET matrix_api.py L128](../../app/schedules/matrix_api.py#L128) | [mobile/lib/features/team_schedule/data/team_schedule_repository.dart](../../mobile/lib/features/team_schedule/data/team_schedule_repository.dart) |
| teamScheduleChange | `/shift-matrix/team/change` | [POST matrix_api.py L134](../../app/schedules/matrix_api.py#L134) | [mobile/lib/features/team_schedule/data/team_schedule_repository.dart](../../mobile/lib/features/team_schedule/data/team_schedule_repository.dart) |
| employeeCurrentShift | `/employees/me/shift/current` | [GET api.py L36](../../app/self_service/api.py#L36) | [mobile/lib/features/home/data/current_shift_provider.dart](../../mobile/lib/features/home/data/current_shift_provider.dart) |
| offices | `/offices` | [POST offices.py L17](../../app/api/v1/endpoints/offices.py#L17), [GET offices.py L30](../../app/api/v1/endpoints/offices.py#L30) | [mobile/lib/features/patrol/data/patrol_repository.dart](../../mobile/lib/features/patrol/data/patrol_repository.dart) |
| verificationSessions | `/biometrics/verification-sessions` | [POST api.py L52](../../app/biometrics/api.py#L52) | [mobile/lib/features/biometric/data/biometric_repository_impl.dart](../../mobile/lib/features/biometric/data/biometric_repository_impl.dart) |
| policyNotices | `/admin/attendance-policies/notices` | [GET policies_api.py L178](../../app/attendance/policies_api.py#L178) | [mobile/lib/features/attendance/data/attendance_providers.dart](../../mobile/lib/features/attendance/data/attendance_providers.dart) |
| attendanceSessions | `/attendance/sessions` | [POST api.py L388](../../app/attendance/api.py#L388) | [mobile/lib/features/attendance/data/attendance_repository_impl.dart](../../mobile/lib/features/attendance/data/attendance_repository_impl.dart) |
| attendanceCheckIn | `/attendance/check-in` | [POST api.py L424](../../app/attendance/api.py#L424) | [mobile/lib/features/attendance/data/attendance_repository_impl.dart](../../mobile/lib/features/attendance/data/attendance_repository_impl.dart) |
| attendanceCheckOut | `/attendance/check-out` | [POST api.py L437](../../app/attendance/api.py#L437) | [mobile/lib/features/attendance/data/attendance_repository_impl.dart](../../mobile/lib/features/attendance/data/attendance_repository_impl.dart) |
| driverDashboard | `/driver/dashboard` | [GET api.py L187](../../app/driver/api.py#L187) | [mobile/lib/features/driver/data/driver_repository.dart](../../mobile/lib/features/driver/data/driver_repository.dart) |
| attendanceBreaks | `/attendance/breaks` | [GET api.py L450](../../app/attendance/api.py#L450) | [mobile/lib/features/attendance/data/attendance_repository_impl.dart](../../mobile/lib/features/attendance/data/attendance_repository_impl.dart) |
| attendanceBreakStart | `/attendance/breaks/start` | [POST api.py L455](../../app/attendance/api.py#L455) | [mobile/lib/features/attendance/data/attendance_repository_impl.dart](../../mobile/lib/features/attendance/data/attendance_repository_impl.dart) |
| attendanceBreakEnd | `/attendance/breaks/end` | [POST api.py L462](../../app/attendance/api.py#L462) | [mobile/lib/features/attendance/data/attendance_repository_impl.dart](../../mobile/lib/features/attendance/data/attendance_repository_impl.dart) |
| attendanceRecords | `/attendance/records` | [GET api.py L177](../../app/attendance/api.py#L177) | Tidak ditemukan referensi langsung |
| myAttendanceRecords | `/attendance/records/me` | [GET api.py L235](../../app/attendance/api.py#L235) | [mobile/lib/features/attendance/data/attendance_repository_impl.dart](../../mobile/lib/features/attendance/data/attendance_repository_impl.dart) |
| attendanceEmergencies | `/attendance/emergencies` | [POST api.py L347](../../app/attendance/api.py#L347) | [mobile/lib/features/attendance/data/emergency_attendance_repository.dart](../../mobile/lib/features/attendance/data/emergency_attendance_repository.dart) |
| attendanceApprovalsPending | `/attendance/approvals/pending` | [GET api.py L290](../../app/attendance/api.py#L290) | [mobile/lib/features/attendance/data/attendance_repository_impl.dart](../../mobile/lib/features/attendance/data/attendance_repository_impl.dart) |
| attendanceReview | `/attendance/records/{}/review` | [POST api.py L364](../../app/attendance/api.py#L364) | [mobile/lib/features/attendance/data/attendance_repository_impl.dart](../../mobile/lib/features/attendance/data/attendance_repository_impl.dart) |
| attendanceSummary | `/attendance/summary` | [GET api.py L382](../../app/attendance/api.py#L382) | [mobile/lib/features/attendance/data/attendance_repository_impl.dart](../../mobile/lib/features/attendance/data/attendance_repository_impl.dart) |
| syncBatches | `/attendance/sync/batches` | [POST api.py L469](../../app/attendance/api.py#L469) | [mobile/lib/features/attendance/data/attendance_sync_service.dart](../../mobile/lib/features/attendance/data/attendance_sync_service.dart) |
| syncPresign | `/sync/presign` | [POST api.py L20](../../app/sync/api.py#L20) | [mobile/lib/core/media/direct_image_uploader.dart](../../mobile/lib/core/media/direct_image_uploader.dart) |
| rosterPosts | `/roster/posts` | [POST api.py L27](../../app/roster/api.py#L27), [GET api.py L40](../../app/roster/api.py#L40) | [mobile/lib/features/roster/data/roster_repository.dart](../../mobile/lib/features/roster/data/roster_repository.dart) |
| rosterAssignments | `/roster/assignments` | [POST api.py L50](../../app/roster/api.py#L50), [GET api.py L57](../../app/roster/api.py#L57) | [mobile/lib/features/roster/data/roster_repository.dart](../../mobile/lib/features/roster/data/roster_repository.dart) |
| shiftSites | `/admin/shifts/sites` | [GET shifts_api.py L59](../../app/schedules/shifts_api.py#L59) | [mobile/lib/features/roster/data/roster_repository.dart](../../mobile/lib/features/roster/data/roster_repository.dart) |
| bkoShifts | `/roster/bko/shifts` | [GET api.py L34](../../app/roster/api.py#L34) | [mobile/lib/features/roster/data/roster_repository.dart](../../mobile/lib/features/roster/data/roster_repository.dart) |
| rosterBko | `/roster/bko` | [POST api.py L106](../../app/roster/api.py#L106) | [mobile/lib/features/roster/data/roster_repository.dart](../../mobile/lib/features/roster/data/roster_repository.dart) |
| rosterHandover | `/roster/assignments/{}/handover` | [POST api.py L78](../../app/roster/api.py#L78), [GET api.py L88](../../app/roster/api.py#L88) | Tidak ditemukan referensi langsung |
| rosterHandoverOverride | `/roster/assignments/{}/handover/override` | [POST api.py L93](../../app/roster/api.py#L93) | Tidak ditemukan referensi langsung |
| leaveTypes | `/leave/types` | [GET api.py L24](../../app/leave/api.py#L24) | [mobile/lib/features/leave/data/leave_repository.dart](../../mobile/lib/features/leave/data/leave_repository.dart) |
| leaveBalances | `/leave/balances` | [GET api.py L29](../../app/leave/api.py#L29) | [mobile/lib/features/leave/data/leave_repository.dart](../../mobile/lib/features/leave/data/leave_repository.dart) |
| leaveRequests | `/leave/requests` | [POST api.py L38](../../app/leave/api.py#L38), [GET api.py L50](../../app/leave/api.py#L50) | [mobile/lib/features/leave/data/leave_repository.dart](../../mobile/lib/features/leave/data/leave_repository.dart) |
| leaveRequest | `/leave/requests/{}` | [GET api.py L66](../../app/leave/api.py#L66) | Tidak ditemukan referensi langsung |
| leaveRequestCancel | `/leave/requests/{}/cancel` | [POST api.py L72](../../app/leave/api.py#L72) | [mobile/lib/features/leave/data/leave_repository.dart](../../mobile/lib/features/leave/data/leave_repository.dart) |
| leaveRequestApprove | `/leave/requests/{}/approve` | [POST api.py L84](../../app/leave/api.py#L84) | [mobile/lib/features/leave/data/leave_repository.dart](../../mobile/lib/features/leave/data/leave_repository.dart) |
| leaveRequestReject | `/leave/requests/{}/reject` | [POST api.py L97](../../app/leave/api.py#L97) | [mobile/lib/features/leave/data/leave_repository.dart](../../mobile/lib/features/leave/data/leave_repository.dart) |
| announcementsMe | `/announcements/me` | [GET api.py L66](../../app/announcements/api.py#L66) | [mobile/lib/features/announcements/data/announcement_repository.dart](../../mobile/lib/features/announcements/data/announcement_repository.dart) |
| announcementRead | `/announcements/{}/read` | [POST api.py L84](../../app/announcements/api.py#L84) | [mobile/lib/features/announcements/data/announcement_repository.dart](../../mobile/lib/features/announcements/data/announcement_repository.dart) |
| announcementAcknowledge | `/announcements/{}/acknowledge` | [POST api.py L95](../../app/announcements/api.py#L95) | [mobile/lib/features/announcements/data/announcement_repository.dart](../../mobile/lib/features/announcements/data/announcement_repository.dart) |
| cleaningAreas | `/cleaning/areas` | [GET api.py L107](../../app/cleaning/api.py#L107), [POST api.py L142](../../app/cleaning/api.py#L142) | Tidak ditemukan referensi langsung |
| cleaningAreaAssignments | `/cleaning/area-assignments` | [GET api.py L170](../../app/cleaning/api.py#L170), [POST api.py L186](../../app/cleaning/api.py#L186) | Tidak ditemukan referensi langsung |
| cleaningDashboard | `/cleaning/dashboard` | [GET api.py L391](../../app/cleaning/api.py#L391) | [mobile/lib/features/cleaning/data/cleaning_repository.dart](../../mobile/lib/features/cleaning/data/cleaning_repository.dart) |
| cleaningChecklists | `/cleaning/checklists` | [POST api.py L464](../../app/cleaning/api.py#L464) | [mobile/lib/features/cleaning/data/cleaning_repository.dart](../../mobile/lib/features/cleaning/data/cleaning_repository.dart) |
| cleaningMaterialNotes | `/cleaning/material-notes` | [POST api.py L483](../../app/cleaning/api.py#L483) | [mobile/lib/features/cleaning/data/cleaning_repository.dart](../../mobile/lib/features/cleaning/data/cleaning_repository.dart) |
| cleaningIssues | `/cleaning/issues` | [POST api.py L502](../../app/cleaning/api.py#L502) | [mobile/lib/features/cleaning/data/cleaning_repository.dart](../../mobile/lib/features/cleaning/data/cleaning_repository.dart) |
| cleaningInspections | `/cleaning/inspections` | [POST api.py L547](../../app/cleaning/api.py#L547) | [mobile/lib/features/cleaning/data/cleaning_repository.dart](../../mobile/lib/features/cleaning/data/cleaning_repository.dart) |
| cleaningActivities | `/cleaning/area-assignments/{}/activities` | [GET api.py L411](../../app/cleaning/api.py#L411) | [mobile/lib/features/cleaning/data/cleaning_repository.dart](../../mobile/lib/features/cleaning/data/cleaning_repository.dart) |
| cleaningIssue | `/cleaning/issues/{}` | [PATCH api.py L533](../../app/cleaning/api.py#L533) | [mobile/lib/features/cleaning/data/cleaning_repository.dart](../../mobile/lib/features/cleaning/data/cleaning_repository.dart) |
| guardCheckpoints | `/guard/checkpoints` | [POST api.py L455](../../app/guard/api.py#L455), [GET api.py L463](../../app/guard/api.py#L463) | [mobile/lib/features/patrol/data/patrol_repository.dart](../../mobile/lib/features/patrol/data/patrol_repository.dart) |
| guardRoutes | `/guard/routes` | [POST api.py L119](../../app/guard/api.py#L119), [GET api.py L127](../../app/guard/api.py#L127) | [mobile/lib/features/patrol/data/patrol_repository.dart](../../mobile/lib/features/patrol/data/patrol_repository.dart) |
| guardRoutesMe | `/guard/routes/me` | [GET api.py L132](../../app/guard/api.py#L132) | [mobile/lib/features/patrol/data/patrol_repository.dart](../../mobile/lib/features/patrol/data/patrol_repository.dart) |
| guardSecuritySchedule | `/guard/security-schedule` | [GET api.py L184](../../app/guard/api.py#L184) | [mobile/lib/features/patrol/data/patrol_repository.dart](../../mobile/lib/features/patrol/data/patrol_repository.dart) |
| guardRouteAssignments | `/guard/route-assignments` | [POST api.py L258](../../app/guard/api.py#L258), [GET api.py L420](../../app/guard/api.py#L420) | [mobile/lib/features/patrol/data/patrol_repository.dart](../../mobile/lib/features/patrol/data/patrol_repository.dart) |
| guardManageableRounds | `/guard/manageable-rounds` | [GET api.py L379](../../app/guard/api.py#L379) | [mobile/lib/features/patrol/data/patrol_repository.dart](../../mobile/lib/features/patrol/data/patrol_repository.dart) |
| guardAssignee | `/guard/route-assignments/{}/assignee` | [PATCH api.py L391](../../app/guard/api.py#L391) | [mobile/lib/features/patrol/data/patrol_repository.dart](../../mobile/lib/features/patrol/data/patrol_repository.dart) |
| guardAssigneeOptions | `/guard/route-assignments/{}/assignee-options` | [GET api.py L385](../../app/guard/api.py#L385) | [mobile/lib/features/patrol/data/patrol_repository.dart](../../mobile/lib/features/patrol/data/patrol_repository.dart) |
| guardTeamStatus | `/guard/team-status` | [GET api.py L620](../../app/guard/api.py#L620) | [mobile/lib/features/patrol/data/patrol_repository.dart](../../mobile/lib/features/patrol/data/patrol_repository.dart) |
| guardTeamAttendance | `/guard/team-attendance` | [GET api.py L640](../../app/guard/api.py#L640) | [mobile/lib/features/patrol/data/patrol_repository.dart](../../mobile/lib/features/patrol/data/patrol_repository.dart) |
| guardScans | `/guard/scans` | [GET api.py L589](../../app/guard/api.py#L589), [POST api.py L649](../../app/guard/api.py#L649) | [mobile/lib/features/patrol/data/patrol_repository.dart](../../mobile/lib/features/patrol/data/patrol_repository.dart) |
| guardSos | `/guard/sos` | [POST api.py L681](../../app/guard/api.py#L681), [GET api.py L689](../../app/guard/api.py#L689) | [mobile/lib/features/emergency/data/sos_outbox.dart](../../mobile/lib/features/emergency/data/sos_outbox.dart) |
| guardNotifications | `/guard/notifications` | [GET api.py L709](../../app/guard/api.py#L709) | [mobile/lib/features/guard_notifications/data/guard_notification_repository.dart](../../mobile/lib/features/guard_notifications/data/guard_notification_repository.dart) |
| guardVisitors | `/guard/visitors` | [POST api.py L199](../../app/guard/api.py#L199), [GET api.py L207](../../app/guard/api.py#L207) | [mobile/lib/features/visitors/data/visitor_repository.dart](../../mobile/lib/features/visitors/data/visitor_repository.dart) |
| guardVisitorSites | `/guard/visitors/sites` | [GET api.py L223](../../app/guard/api.py#L223) | [mobile/lib/features/visitors/data/visitor_repository.dart](../../mobile/lib/features/visitors/data/visitor_repository.dart) |
| guardVisitorPage | `/guard/visitors/page` | [GET api.py L228](../../app/guard/api.py#L228) | [mobile/lib/features/visitors/data/visitor_repository.dart](../../mobile/lib/features/visitors/data/visitor_repository.dart) |
| guardVisitorCheckout | `/guard/visitors/{}/checkout` | [POST api.py L250](../../app/guard/api.py#L250) | [mobile/lib/features/visitors/data/visitor_repository.dart](../../mobile/lib/features/visitors/data/visitor_repository.dart) |
| guardNotificationAck | `/guard/notifications/{}/ack` | [POST api.py L715](../../app/guard/api.py#L715) | [mobile/lib/features/guard_notifications/data/guard_notification_repository.dart](../../mobile/lib/features/guard_notifications/data/guard_notification_repository.dart) |
| employee | `/employees/{}` | [GET employees.py L73](../../app/api/v1/endpoints/employees.py#L73), [PATCH employees.py L82](../../app/api/v1/endpoints/employees.py#L82), [DELETE employees.py L112](../../app/api/v1/endpoints/employees.py#L112) | [mobile/lib/features/roster/data/roster_repository.dart](../../mobile/lib/features/roster/data/roster_repository.dart) |
| employeeOffices | `/employees/{}/offices` | [POST employees.py L124](../../app/api/v1/endpoints/employees.py#L124), [GET employees.py L141](../../app/api/v1/endpoints/employees.py#L141) | Tidak ditemukan referensi langsung |
| office | `/offices/{}` | [GET offices.py L50](../../app/api/v1/endpoints/offices.py#L50), [PATCH offices.py L59](../../app/api/v1/endpoints/offices.py#L59) | Tidak ditemukan referensi langsung |
| verificationSession | `/biometrics/verification-sessions/{}` | Tidak ditemukan | Tidak ditemukan referensi langsung |
| verificationSubmit | `/biometrics/verification-sessions/{}/verify` | [POST api.py L80](../../app/biometrics/api.py#L80) | [mobile/lib/features/biometric/data/biometric_repository_impl.dart](../../mobile/lib/features/biometric/data/biometric_repository_impl.dart) |
| attendanceSession | `/attendance/sessions/{}` | [DELETE api.py L417](../../app/attendance/api.py#L417) | Tidak ditemukan referensi langsung |
| attendanceRecord | `/attendance/records/{}` | [GET api.py L264](../../app/attendance/api.py#L264) | Tidak ditemukan referensi langsung |
| syncBatch | `/attendance/sync/batches/{}` | [GET api.py L483](../../app/attendance/api.py#L483) | Tidak ditemukan referensi langsung |

## Literal tambahan

Pola path di luar tabel konstanta yang cocok dengan rute backend. Kemunculan string tidak membuktikan adanya panggilan. Segmen yang dibangun saat runtime, khususnya /driver/$path di [mobile/lib/features/driver/data/driver_repository.dart](../../mobile/lib/features/driver/data/driver_repository.dart), perlu tes kontrak terpisah.

| Path | Server | Sumber |
|---|---|---|
| `/announcements` | [GET api.py L20](../../app/announcements/api.py#L20), [POST api.py L39](../../app/announcements/api.py#L39) | [mobile/lib/app/router/app_router.dart](../../mobile/lib/app/router/app_router.dart) |
| `/cleaning/activities/{}/photo` | [GET api.py L121](../../app/cleaning/api.py#L121) | [mobile/lib/features/cleaning/data/cleaning_repository.dart](../../mobile/lib/features/cleaning/data/cleaning_repository.dart) |
| `/cleaning/location-issues` | [POST api.py L521](../../app/cleaning/api.py#L521) | [mobile/lib/features/cleaning/data/cleaning_repository.dart](../../mobile/lib/features/cleaning/data/cleaning_repository.dart) |
| `/cleaning/photos` | [POST api.py L453](../../app/cleaning/api.py#L453) | [mobile/lib/features/cleaning/data/cleaning_repository.dart](../../mobile/lib/features/cleaning/data/cleaning_repository.dart) |
| `/cleaning/photos/mine` | [GET api.py L431](../../app/cleaning/api.py#L431) | [mobile/lib/features/cleaning/data/cleaning_repository.dart](../../mobile/lib/features/cleaning/data/cleaning_repository.dart) |
| `/cleaning/shift-board` | [GET api.py L311](../../app/cleaning/api.py#L311) | [mobile/lib/features/cleaning/data/cleaning_repository.dart](../../mobile/lib/features/cleaning/data/cleaning_repository.dart) |
| `/cleaning/shift-board/assignments/{}/members` | [PATCH api.py L333](../../app/cleaning/api.py#L333) | [mobile/lib/features/cleaning/data/cleaning_repository.dart](../../mobile/lib/features/cleaning/data/cleaning_repository.dart) |
| `/driver/activity/sync` | [POST outsourcing.py L349](../../app/driver/outsourcing.py#L349) | [mobile/lib/features/driver/data/driver_outbox.dart](../../mobile/lib/features/driver/data/driver_outbox.dart) |
| `/driver/offline/permits` | [POST offline.py L79](../../app/driver/offline.py#L79) | [mobile/lib/features/driver/data/driver_outbox.dart](../../mobile/lib/features/driver/data/driver_outbox.dart) |
| `/driver/offline/{}/cancel` | [POST offline.py L162](../../app/driver/offline.py#L162) | [mobile/lib/features/driver/data/driver_outbox.dart](../../mobile/lib/features/driver/data/driver_outbox.dart) |
| `/driver/offline/{}/sync` | [POST offline.py L282](../../app/driver/offline.py#L282) | [mobile/lib/features/driver/data/driver_outbox.dart](../../mobile/lib/features/driver/data/driver_outbox.dart) |
| `/guard/incidents/{}/triage` | [PATCH api.py L630](../../app/guard/api.py#L630) | [mobile/lib/features/patrol/data/patrol_repository.dart](../../mobile/lib/features/patrol/data/patrol_repository.dart) |
| `/photo-archive` | [GET photo_archive.py L45](../../app/api/v1/endpoints/photo_archive.py#L45) | [mobile/lib/features/proof/gallery.dart](../../mobile/lib/features/proof/gallery.dart) |
| `/photo-archive/{}` | [GET photo_archive.py L53](../../app/api/v1/endpoints/photo_archive.py#L53) | [mobile/lib/features/proof/gallery.dart](../../mobile/lib/features/proof/gallery.dart) |
| `/photo-policy` | [GET photo_policy.py L75](../../app/api/v1/endpoints/photo_policy.py#L75), [PATCH photo_policy.py L90](../../app/api/v1/endpoints/photo_policy.py#L90) | [mobile/lib/features/proof/gallery.dart](../../mobile/lib/features/proof/gallery.dart) |
| `/photo-privacy` | [POST photo_privacy.py L33](../../app/api/v1/endpoints/photo_privacy.py#L33), [GET photo_privacy.py L57](../../app/api/v1/endpoints/photo_privacy.py#L57) | [mobile/lib/features/proof/gallery.dart](../../mobile/lib/features/proof/gallery.dart) |
| `/photo-reviews` | [POST photo_reviews.py L89](../../app/api/v1/endpoints/photo_reviews.py#L89), [GET photo_reviews.py L159](../../app/api/v1/endpoints/photo_reviews.py#L159) | [mobile/lib/features/proof/review_sync.dart](../../mobile/lib/features/proof/review_sync.dart) |
| `/photo-reviews/mine` | [GET photo_reviews.py L150](../../app/api/v1/endpoints/photo_reviews.py#L150) | [mobile/lib/features/proof/review_sync.dart](../../mobile/lib/features/proof/review_sync.dart) |
| `/reports/overtime/{}` | [POST api.py L342](../../app/phase6/api.py#L342) | [mobile/lib/features/driver/data/driver_repository.dart](../../mobile/lib/features/driver/data/driver_repository.dart) |
| `/roster/handovers` | [GET api.py L69](../../app/roster/api.py#L69) | [mobile/lib/features/roster/data/roster_repository.dart](../../mobile/lib/features/roster/data/roster_repository.dart) |

## Konfigurasi dan flag

Nilai di bawah adalah bawaan kode. Nilai lingkungan aktual tidak dibaca.

| Lapisan | Kendali | Sumber |
|---|---|---|
| Flutter | APP_ENV development, API_BASE_URL emulator, CONNECT_TIMEOUT_SECONDS dan RECEIVE_TIMEOUT_SECONDS 20, COMPRESS_BIOMETRIC_FRAMES dan COMPRESS_PATROL_PHOTOS aktif, ENABLE_PREVIEW_FEATURES mati di rilis secara bawaan, ENABLE_QA_MODE mati | [mobile/lib/config/app_config.dart](../../mobile/lib/config/app_config.dart) |
| Instalasi Android | DEVICE_PROOFS_ENABLED dan DEVICE_REPLACEMENT_ENABLED mati secara bawaan, penggantian bergantung pada proofs | [mobile/lib/core/device/device_identity.dart](../../mobile/lib/core/device/device_identity.dart) |
| Build | Script memilih production, menuntut HTTPS dan meneruskan APP_ENV dan API_BASE_URL. Periksa penandatanganan Gradle sebelum distribusi | [mobile/scripts/build_release.sh](../../mobile/scripts/build_release.sh) |
| Flag runtime | biometric_enabled dan attendance_evidence_enabled mati, preview_pages_enabled mati, image_compression_enabled aktif. Redis memakai satu kunci feature_flags dan fallback pengaturan server | [app/core/feature_flags.py](../../app/core/feature_flags.py), [app/api/v1/config.py](../../app/api/v1/config.py), [mobile/lib/core/config/feature_flags.dart](../../mobile/lib/core/config/feature_flags.dart) |
| Server | device_proofs_enabled, device_registration_enabled, device_replacement_enabled, device_binding_required, device_notifications_enabled, biometric_self_enrollment_enabled dan web_mfa_enabled mati secara bawaan. apk_security_mode off, apk_min_version_code 1. Validasi produksi memeriksa prasyarat khusus | [app/core/config.py](../../app/core/config.py) |
| Kebijakan absensi | TTL sesi 600 detik, batas kirim luring 1440 menit, kebijakan efektif dapat memperpendek. Izin capture dan pengiriman berbeda | [app/attendance/services/session_service.py](../../app/attendance/services/session_service.py), [app/attendance/services/sync_service.py](../../app/attendance/services/sync_service.py) |

## Riwayat skema

Ditemukan 91 revisi dalam satu rantai deklaratif sampai 0091_photo_backups. Ini pemeriksaan referensi down_revision, bukan hasil upgrade atau versi database yang terpasang. Kelompok utama untuk mobile mencakup 0003–0018 (identitas dan operasi awal), 0024–0025 (lokasi dan pelaporan), 0031–0056 (aktivitas dan sinkronisasi), 0060–0064 (perangkat), 0065–0071 (kebijakan), 0072–0084 (Driver), 0085–0087 (akun web) serta 0088–0091 (bukti).

| Revisi | Induk |
|---|---|
| [0001_initial](../../migrations/versions/0001_initial.py) | awal |
| [0002_organization_employee](../../migrations/versions/0002_organization_employee.py) | 0001_initial |
| [0003_biometrics](../../migrations/versions/0003_biometrics.py) | 0002_organization_employee |
| [0004_attendance](../../migrations/versions/0004_attendance.py) | 0003_biometrics |
| [0005_saved_views_and_search](../../migrations/versions/0005_saved_views_and_search.py) | 0004_attendance |
| [0006_onboarding_status](../../migrations/versions/0006_onboarding_status.py) | 0005_saved_views_and_search |
| [0007_att_sync_batch_id](../../migrations/versions/0007_att_sync_batch_id.py) | 0006_onboarding_status |
| [0008_device_binding_and_evidence](../../migrations/versions/0008_device_binding_and_evidence.py) | 0007_att_sync_batch_id |
| [0009_roster_handover_bko](../../migrations/versions/0009_roster_handover_bko.py) | 0008_device_binding_and_evidence |
| [0010_billing_runs](../../migrations/versions/0010_billing_runs.py) | 0009_roster_handover_bko |
| [0011_guard_tour_sos](../../migrations/versions/0011_guard_tour_sos.py) | 0010_billing_runs |
| [0012_sos_lifecycle](../../migrations/versions/0012_sos_lifecycle.py) | 0011_guard_tour_sos |
| [0013_tenant_identity](../../migrations/versions/0013_tenant_identity.py) | 0012_sos_lifecycle |
| [0014_client_companies](../../migrations/versions/0014_client_companies.py) | 0013_tenant_identity |
| [0015_cleaning_service](../../migrations/versions/0015_cleaning_service.py) | 0014_client_companies |
| [0016_shift_matrix](../../migrations/versions/0016_shift_matrix.py) | 0015_cleaning_service |
| [0017_leave_requests](../../migrations/versions/0017_leave_requests.py) | 0016_shift_matrix |
| [0018_announcements](../../migrations/versions/0018_announcements.py) | 0017_leave_requests |
| [0019_site_client_profile](../../migrations/versions/0019_site_client_profile.py) | 0018_announcements |
| [0020_patrol_routes](../../migrations/versions/0020_patrol_routes.py) | 0019_site_client_profile |
| [0021_patrol_route_skips](../../migrations/versions/0021_patrol_route_skips.py) | 0020_patrol_routes |
| [0022_patrol_route_employee](../../migrations/versions/0022_patrol_route_employee.py) | 0021_patrol_route_skips |
| [0023_drop_roster_route_unique](../../migrations/versions/0023_drop_roster_route_unique.py) | 0022_patrol_route_employee |
| [0024_nullable_gps_for_retention](../../migrations/versions/0024_nullable_gps_for_retention.py) | 0023_drop_roster_route_unique |
| [0025_tenant_rls](../../migrations/versions/0025_tenant_rls.py) | 0024_nullable_gps_for_retention |
| [0026_performance_indexes](../../migrations/versions/0026_performance_indexes.py) | 0025_tenant_rls |
| [0027_visitor_logs](../../migrations/versions/0027_visitor_logs.py) | 0026_performance_indexes |
| [0028_employee_service_line](../../migrations/versions/0028_employee_service_line.py) | 0027_visitor_logs |
| [0029_approval_command_levels](../../migrations/versions/0029_approval_command_levels.py) | 0028_employee_service_line |
| [0030_storage_profiles](../../migrations/versions/0030_storage_profiles.py) | 0029_approval_command_levels |
| [0031_patrol_photo_storage](../../migrations/versions/0031_patrol_photo_storage.py) | 0030_storage_profiles |
| [0032_attendance_duration](../../migrations/versions/0032_attendance_duration.py) | 0031_patrol_photo_storage |
| [0033_visitor_checkin_request](../../migrations/versions/0033_visitor_checkin_request.py) | 0032_attendance_duration |
| [0034_roster_attendance_link](../../migrations/versions/0034_roster_attendance_link.py) | 0033_visitor_checkin_request |
| [0035_patrol_incident_triage](../../migrations/versions/0035_patrol_incident_triage.py) | 0034_roster_attendance_link |
| [0036_leave_supervisor_review](../../migrations/versions/0036_leave_supervisor_review.py) | 0035_patrol_incident_triage |
| [0037_shift_matrix_draft](../../migrations/versions/0037_shift_matrix_draft.py) | 0036_leave_supervisor_review |
| [0038_team_shift_workflow](../../migrations/versions/0038_team_shift_workflow.py) | 0037_shift_matrix_draft |
| [0039_cleaning_task_versions](../../migrations/versions/0039_cleaning_task_versions.py) | 0038_team_shift_workflow |
| [0040_cleaning_review_policy](../../migrations/versions/0040_cleaning_review_policy.py) | 0039_cleaning_task_versions |
| [0041_patrol_assignment_progress](../../migrations/versions/0041_patrol_assignment_progress.py) | 0040_cleaning_review_policy |
| [0042_patrol_rounds](../../migrations/versions/0042_patrol_rounds.py) | 0041_patrol_assignment_progress |
| [0043_patrol_route_draft](../../migrations/versions/0043_patrol_route_draft.py) | 0042_patrol_rounds |
| [0044_user_last_login](../../migrations/versions/0044_user_last_login.py) | 0043_patrol_route_draft |
| [0045_cleaning_work_packages](../../migrations/versions/0045_cleaning_work_packages.py) | 0044_user_last_login |
| [0046_cleaning_planning](../../migrations/versions/0046_cleaning_planning.py) | 0045_cleaning_work_packages |
| [0047_cleaning_standards](../../migrations/versions/0047_cleaning_standards.py) | 0046_cleaning_planning |
| [0048_cleaning_photo_activity](../../migrations/versions/0048_cleaning_photo_activity.py) | 0047_cleaning_standards |
| [0049_geofence_action](../../migrations/versions/0049_geofence_action.py) | 0048_cleaning_photo_activity |
| [0050_attendance_sync_results](../../migrations/versions/0050_attendance_sync_results.py) | 0049_geofence_action |
| [0051_patrol_photo_expiry](../../migrations/versions/0051_patrol_photo_expiry.py) | 0050_attendance_sync_results |
| [0052_patrol_weekly_patterns](../../migrations/versions/0052_patrol_weekly_patterns.py) | 0051_patrol_photo_expiry |
| [0053_patrol_publish_draft](../../migrations/versions/0053_patrol_publish_draft.py) | 0052_patrol_weekly_patterns |
| [0054_patrol_pattern_revisions](../../migrations/versions/0054_patrol_pattern_revisions.py) | 0053_patrol_publish_draft |
| [0055_indoor_patrol_qr](../../migrations/versions/0055_indoor_patrol_qr.py) | 0054_patrol_pattern_revisions |
| [0056_checkpoint_field_draft](../../migrations/versions/0056_checkpoint_field_registration.py) | 0055_indoor_patrol_qr |
| [0057_report_assignments](../../migrations/versions/0057_report_assignments.py) | 0056_checkpoint_field_draft |
| [0058_report_editions](../../migrations/versions/0058_report_editions.py) | 0057_report_assignments |
| [0059_personnel_exports](../../migrations/versions/0059_personnel_exports.py) | 0058_report_editions |
| [0060_device_sessions](../../migrations/versions/0060_device_sessions.py) | 0059_personnel_exports |
| [0061_device_challenges](../../migrations/versions/0061_device_challenges.py) | 0060_device_sessions |
| [0062_device_replacements](../../migrations/versions/0062_device_replacements.py) | 0061_device_challenges |
| [0063_web_security](../../migrations/versions/0063_web_security.py) | 0062_device_replacements |
| [0064_apk_risk](../../migrations/versions/0064_apk_risk.py) | 0063_web_security |
| [0065_policy_versions](../../migrations/versions/0065_policy_versions.py) | 0064_apk_risk |
| [0066_policy_runtime](../../migrations/versions/0066_policy_runtime.py) | 0065_policy_versions |
| [0067_policy_description](../../migrations/versions/0067_policy_description.py) | 0066_policy_runtime |
| [0068_policy_workflow](../../migrations/versions/0068_policy_workflow.py) | 0067_policy_description |
| [0069_offline_grants](../../migrations/versions/0069_offline_grants.py) | 0068_policy_workflow |
| [0070_shift_review](../../migrations/versions/0070_shift_review.py) | 0069_offline_grants |
| [0071_site_shifts](../../migrations/versions/0071_site_shifts.py) | 0070_shift_review |
| [0072_driver_service](../../migrations/versions/0072_driver_service.py) | 0071_site_shifts |
| [0073_driver_location](../../migrations/versions/0073_driver_location.py) | 0072_driver_service |
| [0074_driver_transfers](../../migrations/versions/0074_driver_transfers.py) | 0073_driver_location |
| [0075_driver_registry](../../migrations/versions/0075_driver_registry.py) | 0074_driver_transfers |
| [0076_driver_duties](../../migrations/versions/0076_driver_duties.py) | 0075_driver_registry |
| [0077_driver_trips](../../migrations/versions/0077_driver_trips.py) | 0076_driver_duties |
| [0078_driver_reviews](../../migrations/versions/0078_driver_reviews.py) | 0077_driver_trips |
| [0079_driver_offline](../../migrations/versions/0079_driver_offline.py) | 0078_driver_reviews |
| [0080_driver_retention](../../migrations/versions/0080_driver_retention.py) | 0079_driver_offline |
| [0081_driver_placements](../../migrations/versions/0081_driver_placements.py) | 0080_driver_retention |
| [0082_driver_outsourcing](../../migrations/versions/0082_driver_outsourcing.py) | 0081_driver_placements |
| [0083_driver_delegation](../../migrations/versions/0083_driver_delegation.py) | 0082_driver_outsourcing |
| [0084_driver_license_review](../../migrations/versions/0084_driver_license_review.py) | 0083_driver_delegation |
| [0085_web_factors](../../migrations/versions/0085_web_factors.py) | 0084_driver_license_review |
| [0086_passkey_origins](../../migrations/versions/0086_passkey_origins.py) | 0085_web_factors |
| [0087_retired_admins](../../migrations/versions/0087_retired_admins.py) | 0086_passkey_origins |
| [0088_photo_policy](../../migrations/versions/0088_photo_policy.py) | 0087_retired_admins |
| [0089_photo_reviews](../../migrations/versions/0089_photo_reviews.py) | 0088_photo_policy |
| [0090_photo_exports](../../migrations/versions/0090_photo_exports.py) | 0089_photo_reviews |
| [0091_photo_backups](../../migrations/versions/0091_photo_backups.py) | 0090_photo_exports |

## Tes Flutter yang ditemukan

Daftar berkas berdasarkan pola mobile/test/**/*_test.dart. Angka menunjukkan deklarasi tekstual test atau testWidgets, termasuk deklarasi di dalam loop. Tidak mencerminkan jumlah kasus runtime atau persentase coverage. Tidak ditemukan direktori mobile/integration_test. Tes backend terkait tercantum di [progres](progress.md).

| Berkas | Deklarasi |
|---|---:|
| [mobile/test/config/app_config_test.dart](../../mobile/test/config/app_config_test.dart) | 7 |
| [mobile/test/core/error/app_exception_mapper_test.dart](../../mobile/test/core/error/app_exception_mapper_test.dart) | 4 |
| [mobile/test/core/identity/user_capabilities_test.dart](../../mobile/test/core/identity/user_capabilities_test.dart) | 4 |
| [mobile/test/core/media/direct_image_uploader_test.dart](../../mobile/test/core/media/direct_image_uploader_test.dart) | 4 |
| [mobile/test/core/media/image_compressor_test.dart](../../mobile/test/core/media/image_compressor_test.dart) | 3 |
| [mobile/test/core/network/api_client_refresh_test.dart](../../mobile/test/core/network/api_client_refresh_test.dart) | 3 |
| [mobile/test/core/network/api_client_test.dart](../../mobile/test/core/network/api_client_test.dart) | 3 |
| [mobile/test/core/network/offset_list_test.dart](../../mobile/test/core/network/offset_list_test.dart) | 1 |
| [mobile/test/core/sync/background_refresh_test.dart](../../mobile/test/core/sync/background_refresh_test.dart) | 1 |
| [mobile/test/core/sync/operation_sync_controller_test.dart](../../mobile/test/core/sync/operation_sync_controller_test.dart) | 2 |
| [mobile/test/core/sync/operation_sync_queue_test.dart](../../mobile/test/core/sync/operation_sync_queue_test.dart) | 4 |
| [mobile/test/features/announcement_refresh_test.dart](../../mobile/test/features/announcement_refresh_test.dart) | 1 |
| [mobile/test/features/attendance/attendance_break_test.dart](../../mobile/test/features/attendance/attendance_break_test.dart) | 2 |
| [mobile/test/features/attendance/attendance_controller_test.dart](../../mobile/test/features/attendance/attendance_controller_test.dart) | 6 |
| [mobile/test/features/attendance/attendance_flow_screen_test.dart](../../mobile/test/features/attendance/attendance_flow_screen_test.dart) | 8 |
| [mobile/test/features/attendance/attendance_history_controller_test.dart](../../mobile/test/features/attendance/attendance_history_controller_test.dart) | 4 |
| [mobile/test/features/attendance/attendance_history_screen_test.dart](../../mobile/test/features/attendance/attendance_history_screen_test.dart) | 3 |
| [mobile/test/features/attendance/attendance_repository_test.dart](../../mobile/test/features/attendance/attendance_repository_test.dart) | 6 |
| [mobile/test/features/attendance/attendance_sync_queue_test.dart](../../mobile/test/features/attendance/attendance_sync_queue_test.dart) | 6 |
| [mobile/test/features/auth/auth_repository_test.dart](../../mobile/test/features/auth/auth_repository_test.dart) | 8 |
| [mobile/test/features/auth/device_proofs_test.dart](../../mobile/test/features/auth/device_proofs_test.dart) | 5 |
| [mobile/test/features/biometric/biometric_capability_test.dart](../../mobile/test/features/biometric/biometric_capability_test.dart) | 2 |
| [mobile/test/features/biometric/biometric_repository_test.dart](../../mobile/test/features/biometric/biometric_repository_test.dart) | 1 |
| [mobile/test/features/biometric/evidence_capture_controller_test.dart](../../mobile/test/features/biometric/evidence_capture_controller_test.dart) | 4 |
| [mobile/test/features/biometric/evidence_capture_screen_test.dart](../../mobile/test/features/biometric/evidence_capture_screen_test.dart) | 2 |
| [mobile/test/features/biometric/verification_controller_test.dart](../../mobile/test/features/biometric/verification_controller_test.dart) | 4 |
| [mobile/test/features/biometric/verification_screen_test.dart](../../mobile/test/features/biometric/verification_screen_test.dart) | 2 |
| [mobile/test/features/cleaning/cleaning_screen_test.dart](../../mobile/test/features/cleaning/cleaning_screen_test.dart) | 11 |
| [mobile/test/features/driver/driver_dashboard_test.dart](../../mobile/test/features/driver/driver_dashboard_test.dart) | 8 |
| [mobile/test/features/driver/driver_offline_test.dart](../../mobile/test/features/driver/driver_offline_test.dart) | 2 |
| [mobile/test/features/driver/driver_reviews_test.dart](../../mobile/test/features/driver/driver_reviews_test.dart) | 2 |
| [mobile/test/features/emergency/sos_outbox_test.dart](../../mobile/test/features/emergency/sos_outbox_test.dart) | 2 |
| [mobile/test/features/emergency/sos_repository_test.dart](../../mobile/test/features/emergency/sos_repository_test.dart) | 2 |
| [mobile/test/features/field_repositories_test.dart](../../mobile/test/features/field_repositories_test.dart) | 3 |
| [mobile/test/features/guard_notifications/guard_notification_test.dart](../../mobile/test/features/guard_notifications/guard_notification_test.dart) | 2 |
| [mobile/test/features/home/app_shell_test.dart](../../mobile/test/features/home/app_shell_test.dart) | 1 |
| [mobile/test/features/home/dashboard_screen_test.dart](../../mobile/test/features/home/dashboard_screen_test.dart) | 12 |
| [mobile/test/features/leave/leave_models_test.dart](../../mobile/test/features/leave/leave_models_test.dart) | 6 |
| [mobile/test/features/patrol/replace_patrol_worker_screen_test.dart](../../mobile/test/features/patrol/replace_patrol_worker_screen_test.dart) | 1 |
| [mobile/test/features/roster/bko_candidate_test.dart](../../mobile/test/features/roster/bko_candidate_test.dart) | 1 |
| [mobile/test/features/roster/site_shift_test.dart](../../mobile/test/features/roster/site_shift_test.dart) | 1 |
| [mobile/test/features/visitors/visitor_log_screen_test.dart](../../mobile/test/features/visitors/visitor_log_screen_test.dart) | 2 |
| [mobile/test/proof_test.dart](../../mobile/test/proof_test.dart) | 4 |
| [mobile/test/widget_test.dart](../../mobile/test/widget_test.dart) | 3 |
