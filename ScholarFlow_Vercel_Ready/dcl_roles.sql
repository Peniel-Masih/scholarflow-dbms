CREATE ROLE scholarship_viewer;
GRANT SELECT ON students, scholarships, vw_eligible_matches TO scholarship_viewer;

CREATE ROLE scholarship_admin;
GRANT SELECT, INSERT, UPDATE, DELETE ON students, financial_profiles, scholarships, applications, disbursements TO scholarship_admin;

REVOKE DELETE ON students FROM scholarship_viewer;
