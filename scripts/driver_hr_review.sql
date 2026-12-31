-- Read-only. Pass one authorized organization UUID through psql -v organization_id=...
SELECT a.organization_id, a.office_id, a.employee_id, a.id AS record_id, a.attendance_date,
       CASE WHEN a.roster_assignment_id IS NULL THEN 'Tanpa roster'
            WHEN r.id IS NULL THEN 'Roster tidak cocok'
            ELSE 'Layanan belum terverifikasi' END AS reason
FROM attendance_records a
LEFT JOIN roster_assignments r ON r.id=a.roster_assignment_id AND r.organization_id=a.organization_id
    AND r.employee_id=a.employee_id AND r.office_id=a.office_id
WHERE a.organization_id = :'organization_id'::uuid AND a.service_line_at_entry IS NULL
ORDER BY a.organization_id, a.office_id, a.attendance_date, a.id;
