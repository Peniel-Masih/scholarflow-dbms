import os
import re
import json
import time
import random
import sqlite3
import threading
import webbrowser
from datetime import datetime
from urllib.parse import urlparse, parse_qs
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
DB_PATH = "/tmp/college.db" if os.environ.get("VERCEL") else os.path.join(BASE_DIR, "college.db")
SCHEMA_SQL = """PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS vw_eligible_matches;
DROP VIEW IF EXISTS vw_scheme_analytics;
DROP TABLE IF EXISTS disbursements;
DROP TABLE IF EXISTS applications;
DROP TABLE IF EXISTS financial_profiles;
DROP TABLE IF EXISTS scholarships;
DROP TABLE IF EXISTS students;

CREATE TABLE students (
    roll_no INTEGER PRIMARY KEY,
    student_name TEXT NOT NULL,
    section TEXT NOT NULL CHECK (section IN ('A', 'B', 'C', 'D')),
    cgpa REAL NOT NULL CHECK (cgpa >= 0 AND cgpa <= 10),
    percentage REAL NOT NULL CHECK (percentage >= 0 AND percentage <= 100)
);

CREATE TABLE financial_profiles (
    profile_id INTEGER PRIMARY KEY AUTOINCREMENT,
    roll_no INTEGER NOT NULL UNIQUE,
    annual_family_income REAL NOT NULL CHECK (annual_family_income >= 0),
    category TEXT NOT NULL CHECK (category IN ('General', 'OBC', 'SC', 'ST', 'EWS')),
    income_cert_no TEXT NOT NULL UNIQUE,
    bank_account TEXT NOT NULL,
    ifsc_code TEXT NOT NULL,
    FOREIGN KEY (roll_no) REFERENCES students(roll_no) ON DELETE CASCADE
);

CREATE TABLE scholarships (
    scholarship_id INTEGER PRIMARY KEY AUTOINCREMENT,
    scheme_name TEXT NOT NULL UNIQUE,
    provider_type TEXT NOT NULL CHECK (provider_type IN ('Merit', 'Need-Based', 'Government', 'Sports/Special')),
    min_cgpa REAL NOT NULL CHECK (min_cgpa >= 0 AND min_cgpa <= 10),
    max_income REAL NOT NULL CHECK (max_income >= 0),
    amount REAL NOT NULL CHECK (amount > 0),
    total_slots INTEGER NOT NULL CHECK (total_slots > 0),
    filled_slots INTEGER NOT NULL DEFAULT 0 CHECK (filled_slots >= 0),
    deadline TEXT NOT NULL
);

CREATE TABLE applications (
    application_id INTEGER PRIMARY KEY AUTOINCREMENT,
    roll_no INTEGER NOT NULL,
    scholarship_id INTEGER NOT NULL,
    applied_date TEXT NOT NULL DEFAULT (date('now')),
    status TEXT NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending', 'Approved', 'Rejected')),
    remarks TEXT DEFAULT '',
    UNIQUE (roll_no, scholarship_id),
    FOREIGN KEY (roll_no) REFERENCES students(roll_no) ON DELETE CASCADE,
    FOREIGN KEY (scholarship_id) REFERENCES scholarships(scholarship_id) ON DELETE CASCADE
);

CREATE TABLE disbursements (
    disbursement_id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL UNIQUE,
    amount_paid REAL NOT NULL CHECK (amount_paid > 0),
    payment_date TEXT NOT NULL DEFAULT (date('now')),
    transaction_ref TEXT NOT NULL UNIQUE,
    payment_mode TEXT NOT NULL CHECK (payment_mode IN ('DBT', 'NEFT', 'RTGS', 'UPI')),
    FOREIGN KEY (application_id) REFERENCES applications(application_id) ON DELETE CASCADE
);

CREATE TRIGGER trg_app_insert_approved
BEFORE INSERT ON applications
WHEN NEW.status = 'Approved'
BEGIN
    SELECT CASE
        WHEN (SELECT filled_slots >= total_slots FROM scholarships WHERE scholarship_id = NEW.scholarship_id)
        THEN RAISE(ABORT, 'Slot limit reached: all slots for this scholarship are already filled.')
    END;
    UPDATE scholarships SET filled_slots = filled_slots + 1 WHERE scholarship_id = NEW.scholarship_id;
END;

CREATE TRIGGER trg_app_update_to_approved
BEFORE UPDATE OF status ON applications
WHEN OLD.status <> 'Approved' AND NEW.status = 'Approved'
BEGIN
    SELECT CASE
        WHEN (SELECT filled_slots >= total_slots FROM scholarships WHERE scholarship_id = NEW.scholarship_id)
        THEN RAISE(ABORT, 'Slot limit reached: all slots for this scholarship are already filled.')
    END;
    UPDATE scholarships SET filled_slots = filled_slots + 1 WHERE scholarship_id = NEW.scholarship_id;
END;

CREATE TRIGGER trg_app_update_from_approved
AFTER UPDATE OF status ON applications
WHEN OLD.status = 'Approved' AND NEW.status <> 'Approved'
BEGIN
    UPDATE scholarships SET filled_slots = MAX(filled_slots - 1, 0) WHERE scholarship_id = OLD.scholarship_id;
END;

CREATE TRIGGER trg_app_delete_approved
AFTER DELETE ON applications
WHEN OLD.status = 'Approved'
BEGIN
    UPDATE scholarships SET filled_slots = MAX(filled_slots - 1, 0) WHERE scholarship_id = OLD.scholarship_id;
END;

CREATE VIEW vw_eligible_matches AS
SELECT
    s.roll_no,
    s.student_name,
    s.section,
    s.cgpa,
    s.percentage,
    fp.annual_family_income,
    fp.category,
    sc.scholarship_id,
    sc.scheme_name,
    sc.provider_type,
    sc.min_cgpa,
    sc.max_income,
    sc.amount,
    sc.total_slots,
    sc.filled_slots,
    CASE WHEN a.application_id IS NOT NULL THEN 1 ELSE 0 END AS already_applied,
    COALESCE(a.status, 'Not Applied') AS application_status
FROM students s
INNER JOIN financial_profiles fp ON s.roll_no = fp.roll_no
INNER JOIN scholarships sc
    ON s.cgpa >= sc.min_cgpa
   AND fp.annual_family_income <= sc.max_income
LEFT JOIN applications a
    ON a.roll_no = s.roll_no
   AND a.scholarship_id = sc.scholarship_id;

CREATE VIEW vw_scheme_analytics AS
SELECT
    sc.scholarship_id,
    sc.scheme_name,
    sc.provider_type,
    sc.min_cgpa,
    sc.max_income,
    sc.amount,
    sc.total_slots,
    sc.filled_slots,
    sc.deadline,
    COUNT(DISTINCT a.application_id) AS total_applications,
    COUNT(DISTINCT CASE WHEN a.status = 'Approved' THEN a.application_id END) AS approved_count,
    COUNT(DISTINCT CASE WHEN a.status = 'Pending' THEN a.application_id END) AS pending_count,
    COUNT(DISTINCT CASE WHEN a.status = 'Rejected' THEN a.application_id END) AS rejected_count,
    COALESCE(SUM(d.amount_paid), 0) AS total_disbursed
FROM scholarships sc
LEFT JOIN applications a ON sc.scholarship_id = a.scholarship_id
LEFT JOIN disbursements d ON a.application_id = d.application_id
GROUP BY sc.scholarship_id;

INSERT INTO students (roll_no, student_name, section, cgpa, percentage) VALUES
(1, 'Aarav Sharma', 'A', 8.45, 84.50),
(2, 'Vivaan Verma', 'B', 7.82, 78.20),
(3, 'Aditya Singh', 'C', 9.12, 91.20),
(4, 'Arjun Gupta', 'D', 6.95, 69.50),
(5, 'Reyansh Kumar', 'A', 8.76, 87.60),
(6, 'Krishna Patel', 'B', 7.45, 74.50),
(7, 'Ishaan Mehta', 'C', 9.35, 93.50),
(8, 'Shaurya Jain', 'D', 8.10, 81.00),
(9, 'Atharv Mishra', 'A', 6.85, 68.50),
(10, 'Dhruv Agarwal', 'B', 7.95, 79.50),
(11, 'Ananya Sharma', 'C', 9.25, 92.50),
(12, 'Diya Verma', 'D', 8.55, 85.50),
(13, 'Aadhya Singh', 'A', 7.65, 76.50),
(14, 'Saanvi Gupta', 'B', 8.90, 89.00),
(15, 'Pari Kumar', 'C', 6.75, 67.50),
(16, 'Myra Patel', 'D', 9.05, 90.50),
(17, 'Riya Mehta', 'A', 8.25, 82.50),
(18, 'Ira Jain', 'B', 7.35, 73.50),
(19, 'Anika Mishra', 'C', 8.65, 86.50),
(20, 'Kiara Agarwal', 'D', 9.45, 94.50),
(21, 'Kabir Sharma', 'A', 7.55, 75.50),
(22, 'Rudra Verma', 'B', 8.35, 83.50),
(23, 'Dev Singh', 'C', 6.95, 69.50),
(24, 'Yash Gupta', 'D', 9.15, 91.50),
(25, 'Ayaan Kumar', 'A', 8.05, 80.50),
(26, 'Aryan Patel', 'B', 7.75, 77.50),
(27, 'Vihaan Mehta', 'C', 9.55, 95.50),
(28, 'Om Jain', 'D', 6.65, 66.50),
(29, 'Raghav Mishra', 'A', 8.85, 88.50),
(30, 'Krish Agarwal', 'B', 7.25, 72.50),
(31, 'Sneha Sharma', 'C', 8.75, 87.50),
(32, 'Priya Verma', 'D', 9.05, 90.50),
(33, 'Neha Singh', 'A', 7.85, 78.50),
(34, 'Kavya Gupta', 'B', 8.95, 89.50),
(35, 'Meera Kumar', 'C', 6.55, 65.50),
(36, 'Ishita Patel', 'D', 9.35, 93.50),
(37, 'Pooja Mehta', 'A', 8.15, 81.50),
(38, 'Simran Jain', 'B', 7.05, 70.50),
(39, 'Tanvi Mishra', 'C', 8.55, 85.50),
(40, 'Avni Agarwal', 'D', 9.65, 96.50),
(41, 'Rahul Sharma', 'A', 7.45, 74.50),
(42, 'Amit Verma', 'B', 8.25, 82.50),
(43, 'Rohit Singh', 'C', 6.85, 68.50),
(44, 'Karan Gupta', 'D', 9.25, 92.50),
(45, 'Mohit Kumar', 'A', 8.65, 86.50),
(46, 'Vansh Patel', 'B', 7.95, 79.50),
(47, 'Harsh Mehta', 'C', 9.15, 91.50),
(48, 'Nikhil Jain', 'D', 6.75, 67.50),
(49, 'Samar Mishra', 'A', 8.45, 84.50),
(50, 'Ansh Agarwal', 'B', 7.65, 76.50),
(51, 'Palak Sharma', 'C', 9.05, 90.50),
(52, 'Khushi Verma', 'D', 8.35, 83.50),
(53, 'Muskan Singh', 'A', 7.15, 71.50),
(54, 'Ritika Gupta', 'B', 8.85, 88.50),
(55, 'Shreya Kumar', 'C', 6.95, 69.50),
(56, 'Nandini Patel', 'D', 9.45, 94.50),
(57, 'Aarohi Mehta', 'A', 8.05, 80.50),
(58, 'Tanya Jain', 'B', 7.55, 75.50),
(59, 'Mahi Mishra', 'C', 8.95, 89.50),
(60, 'Navya Agarwal', 'D', 9.75, 97.50),
(61, 'Pranav Sharma', 'A', 7.35, 73.50),
(62, 'Piyush Purohit', 'B', 8.75, 87.50),
(63, 'Manav Singh', 'C', 6.65, 66.50),
(64, 'Siddharth Gupta', 'D', 9.15, 91.50),
(65, 'Akash Kumar', 'A', 8.55, 85.50),
(66, 'Varun Patel', 'B', 7.85, 78.50),
(67, 'Abhinav Mehta', 'C', 9.35, 93.50),
(68, 'Deepak Jain', 'D', 6.45, 64.50),
(69, 'Rishabh Mishra', 'A', 8.15, 81.50),
(70, 'Tarun Agarwal', 'B', 7.05, 70.50),
(71, 'Anmol Sharma', 'C', 9.25, 92.50),
(72, 'Gaurav Verma', 'D', 8.45, 84.50),
(73, 'Sakshi Singh', 'A', 7.75, 77.50),
(74, 'Divya Gupta', 'B', 8.65, 86.50),
(75, 'Payal Kumar', 'C', 6.85, 68.50),
(76, 'Aashi Patel', 'D', 9.55, 95.50),
(77, 'Rohan Mehta', 'A', 8.25, 82.50),
(78, 'Sahil Jain', 'B', 7.95, 79.50),
(79, 'Aman Mishra', 'C', 8.75, 87.50),
(80, 'Kartik Agarwal', 'D', 9.05, 90.50);

INSERT INTO financial_profiles (roll_no, annual_family_income, category, income_cert_no, bank_account, ifsc_code) VALUES
(1, 180000.00, 'General', 'INC-UK-2026-0001', '389012450001', 'SBIN0000630'),
(2, 240000.00, 'OBC', 'INC-UK-2026-0002', '389012450002', 'PUNB0142800'),
(3, 310000.00, 'EWS', 'INC-UK-2026-0003', '389012450003', 'HDFC0000225'),
(4, 145000.00, 'SC', 'INC-UK-2026-0004', '389012450004', 'ICIC0000164'),
(5, 420000.00, 'General', 'INC-UK-2026-0005', '389012450005', 'BARB0DEHRAD'),
(6, 210000.00, 'OBC', 'INC-UK-2026-0006', '389012450006', 'SBIN0000630'),
(7, 560000.00, 'EWS', 'INC-UK-2026-0007', '389012450007', 'PUNB0142800'),
(8, 380000.00, 'ST', 'INC-UK-2026-0008', '389012450008', 'HDFC0000225'),
(9, 160000.00, 'General', 'INC-UK-2026-0009', '389012450009', 'ICIC0000164'),
(10, 290000.00, 'OBC', 'INC-UK-2026-0010', '389012450010', 'BARB0DEHRAD'),
(11, 480000.00, 'General', 'INC-UK-2026-0011', '389012450011', 'SBIN0000630'),
(12, 225000.00, 'OBC', 'INC-UK-2026-0012', '389012450012', 'PUNB0142800'),
(13, 195000.00, 'EWS', 'INC-UK-2026-0013', '389012450013', 'HDFC0000225'),
(14, 620000.00, 'SC', 'INC-UK-2026-0014', '389012450014', 'ICIC0000164'),
(15, 135000.00, 'General', 'INC-UK-2026-0015', '389012450015', 'BARB0DEHRAD'),
(16, 740000.00, 'OBC', 'INC-UK-2026-0016', '389012450016', 'SBIN0000630'),
(17, 275000.00, 'EWS', 'INC-UK-2026-0017', '389012450017', 'PUNB0142800'),
(18, 170000.00, 'ST', 'INC-UK-2026-0018', '389012450018', 'HDFC0000225'),
(19, 340000.00, 'General', 'INC-UK-2026-0019', '389012450019', 'ICIC0000164'),
(20, 510000.00, 'OBC', 'INC-UK-2026-0020', '389012450020', 'BARB0DEHRAD'),
(21, 205000.00, 'General', 'INC-UK-2026-0021', '389012450021', 'SBIN0000630'),
(22, 460000.00, 'OBC', 'INC-UK-2026-0022', '389012450022', 'PUNB0142800'),
(23, 150000.00, 'EWS', 'INC-UK-2026-0023', '389012450023', 'HDFC0000225'),
(24, 390000.00, 'SC', 'INC-UK-2026-0024', '389012450024', 'ICIC0000164'),
(25, 260000.00, 'General', 'INC-UK-2026-0025', '389012450025', 'BARB0DEHRAD'),
(26, 320000.00, 'OBC', 'INC-UK-2026-0026', '389012450026', 'SBIN0000630'),
(27, 810000.00, 'EWS', 'INC-UK-2026-0027', '389012450027', 'PUNB0142800'),
(28, 125000.00, 'ST', 'INC-UK-2026-0028', '389012450028', 'HDFC0000225'),
(29, 295000.00, 'General', 'INC-UK-2026-0029', '389012450029', 'ICIC0000164'),
(30, 185000.00, 'OBC', 'INC-UK-2026-0030', '389012450030', 'BARB0DEHRAD'),
(31, 430000.00, 'General', 'INC-UK-2026-0031', '389012450031', 'SBIN0000630'),
(32, 540000.00, 'OBC', 'INC-UK-2026-0032', '389012450032', 'PUNB0142800'),
(33, 235000.00, 'EWS', 'INC-UK-2026-0033', '389012450033', 'HDFC0000225'),
(34, 360000.00, 'SC', 'INC-UK-2026-0034', '389012450034', 'ICIC0000164'),
(35, 140000.00, 'General', 'INC-UK-2026-0035', '389012450035', 'BARB0DEHRAD'),
(36, 670000.00, 'OBC', 'INC-UK-2026-0036', '389012450036', 'SBIN0000630'),
(37, 280000.00, 'EWS', 'INC-UK-2026-0037', '389012450037', 'PUNB0142800'),
(38, 165000.00, 'ST', 'INC-UK-2026-0038', '389012450038', 'HDFC0000225'),
(39, 315000.00, 'General', 'INC-UK-2026-0039', '389012450039', 'ICIC0000164'),
(40, 720000.00, 'OBC', 'INC-UK-2026-0040', '389012450040', 'BARB0DEHRAD'),
(41, 195000.00, 'General', 'INC-UK-2026-0041', '389012450041', 'SBIN0000630'),
(42, 255000.00, 'OBC', 'INC-UK-2026-0042', '389012450042', 'PUNB0142800'),
(43, 325000.00, 'EWS', 'INC-UK-2026-0043', '389012450043', 'HDFC0000225'),
(44, 160000.00, 'SC', 'INC-UK-2026-0044', '389012450044', 'ICIC0000164'),
(45, 435000.00, 'General', 'INC-UK-2026-0045', '389012450045', 'BARB0DEHRAD'),
(46, 225000.00, 'OBC', 'INC-UK-2026-0046', '389012450046', 'SBIN0000630'),
(47, 575000.00, 'EWS', 'INC-UK-2026-0047', '389012450047', 'PUNB0142800'),
(48, 395000.00, 'ST', 'INC-UK-2026-0048', '389012450048', 'HDFC0000225'),
(49, 175000.00, 'General', 'INC-UK-2026-0049', '389012450049', 'ICIC0000164'),
(50, 305000.00, 'OBC', 'INC-UK-2026-0050', '389012450050', 'BARB0DEHRAD'),
(51, 495000.00, 'General', 'INC-UK-2026-0051', '389012450051', 'SBIN0000630'),
(52, 240000.00, 'OBC', 'INC-UK-2026-0052', '389012450052', 'PUNB0142800'),
(53, 210000.00, 'EWS', 'INC-UK-2026-0053', '389012450053', 'HDFC0000225'),
(54, 635000.00, 'SC', 'INC-UK-2026-0054', '389012450054', 'ICIC0000164'),
(55, 150000.00, 'General', 'INC-UK-2026-0055', '389012450055', 'BARB0DEHRAD'),
(56, 755000.00, 'OBC', 'INC-UK-2026-0056', '389012450056', 'SBIN0000630'),
(57, 290000.00, 'EWS', 'INC-UK-2026-0057', '389012450057', 'PUNB0142800'),
(58, 185000.00, 'ST', 'INC-UK-2026-0058', '389012450058', 'HDFC0000225'),
(59, 355000.00, 'General', 'INC-UK-2026-0059', '389012450059', 'ICIC0000164'),
(60, 525000.00, 'OBC', 'INC-UK-2026-0060', '389012450060', 'BARB0DEHRAD'),
(61, 220000.00, 'General', 'INC-UK-2026-0061', '389012450061', 'SBIN0000630'),
(62, 475000.00, 'OBC', 'INC-UK-2026-0062', '389012450062', 'PUNB0142800'),
(63, 165000.00, 'EWS', 'INC-UK-2026-0063', '389012450063', 'HDFC0000225'),
(64, 405000.00, 'SC', 'INC-UK-2026-0064', '389012450064', 'ICIC0000164'),
(65, 275000.00, 'General', 'INC-UK-2026-0065', '389012450065', 'BARB0DEHRAD'),
(66, 335000.00, 'OBC', 'INC-UK-2026-0066', '389012450066', 'SBIN0000630'),
(67, 825000.00, 'EWS', 'INC-UK-2026-0067', '389012450067', 'PUNB0142800'),
(68, 140000.00, 'ST', 'INC-UK-2026-0068', '389012450068', 'HDFC0000225'),
(69, 310000.00, 'General', 'INC-UK-2026-0069', '389012450069', 'ICIC0000164'),
(70, 200000.00, 'OBC', 'INC-UK-2026-0070', '389012450070', 'BARB0DEHRAD'),
(71, 445000.00, 'General', 'INC-UK-2026-0071', '389012450071', 'SBIN0000630'),
(72, 555000.00, 'OBC', 'INC-UK-2026-0072', '389012450072', 'PUNB0142800'),
(73, 250000.00, 'EWS', 'INC-UK-2026-0073', '389012450073', 'HDFC0000225'),
(74, 375000.00, 'SC', 'INC-UK-2026-0074', '389012450074', 'ICIC0000164'),
(75, 155000.00, 'General', 'INC-UK-2026-0075', '389012450075', 'BARB0DEHRAD'),
(76, 685000.00, 'OBC', 'INC-UK-2026-0076', '389012450076', 'SBIN0000630'),
(77, 295000.00, 'EWS', 'INC-UK-2026-0077', '389012450077', 'PUNB0142800'),
(78, 180000.00, 'ST', 'INC-UK-2026-0078', '389012450078', 'HDFC0000225'),
(79, 330000.00, 'General', 'INC-UK-2026-0079', '389012450079', 'ICIC0000164'),
(80, 735000.00, 'OBC', 'INC-UK-2026-0080', '389012450080', 'BARB0DEHRAD');

INSERT INTO scholarships (scheme_name, provider_type, min_cgpa, max_income, amount, total_slots, deadline) VALUES
('Chancellor Merit Excellence Award', 'Merit', 9.00, 1200000.00, 50000.00, 12, '2026-12-31'),
('PM-Vidyalaxmi Need-Based Grant', 'Need-Based', 7.00, 250000.00, 35000.00, 15, '2026-12-28'),
('National Post-Matric Scholarship', 'Government', 6.50, 220000.00, 25000.00, 20, '2027-01-15'),
('Uttarakhand State Domicile Aid', 'Government', 7.50, 450000.00, 30000.00, 14, '2027-01-10'),
('Tech Innovators Tuition Waiver', 'Merit', 8.50, 600000.00, 40000.00, 10, '2026-12-25'),
('EWS Academic Support Fund', 'Need-Based', 6.80, 350000.00, 20000.00, 18, '2027-01-20');

INSERT INTO applications (roll_no, scholarship_id, applied_date, status, remarks) VALUES
(3, 1, '2026-11-04', 'Approved', 'Verified academic transcript & income certificate'),
(7, 1, '2026-11-06', 'Approved', 'Verified academic transcript & income certificate'),
(11, 1, '2026-11-08', 'Approved', 'Verified academic transcript & income certificate'),
(16, 1, '2026-11-10', 'Pending', 'Awaiting committee verification'),
(20, 1, '2026-11-12', 'Pending', 'Awaiting committee verification'),
(24, 1, '2026-11-14', 'Rejected', 'Incomplete supporting income affidavit'),
(1, 2, '2026-11-16', 'Approved', 'Verified academic transcript & income certificate'),
(2, 2, '2026-11-18', 'Approved', 'Verified academic transcript & income certificate'),
(6, 2, '2026-11-20', 'Approved', 'Verified academic transcript & income certificate'),
(12, 2, '2026-11-22', 'Pending', 'Awaiting committee verification'),
(13, 2, '2026-11-24', 'Pending', 'Awaiting committee verification'),
(18, 2, '2026-11-25', 'Rejected', 'Incomplete supporting income affidavit'),
(1, 3, '2026-11-26', 'Approved', 'Verified academic transcript & income certificate'),
(4, 3, '2026-11-27', 'Approved', 'Verified academic transcript & income certificate'),
(6, 3, '2026-11-28', 'Pending', 'Awaiting committee verification'),
(9, 3, '2026-11-29', 'Pending', 'Awaiting committee verification'),
(13, 3, '2026-11-04', 'Rejected', 'Incomplete supporting income affidavit'),
(1, 4, '2026-11-06', 'Approved', 'Verified academic transcript & income certificate'),
(2, 4, '2026-11-08', 'Approved', 'Verified academic transcript & income certificate'),
(3, 4, '2026-11-10', 'Pending', 'Awaiting committee verification'),
(5, 4, '2026-11-12', 'Pending', 'Awaiting committee verification'),
(3, 5, '2026-11-14', 'Approved', 'Verified academic transcript & income certificate'),
(5, 5, '2026-11-16', 'Approved', 'Verified academic transcript & income certificate'),
(7, 5, '2026-11-18', 'Pending', 'Awaiting committee verification'),
(11, 5, '2026-11-20', 'Pending', 'Awaiting committee verification'),
(12, 5, '2026-11-22', 'Rejected', 'Incomplete supporting income affidavit'),
(1, 6, '2026-11-24', 'Approved', 'Verified academic transcript & income certificate'),
(2, 6, '2026-11-25', 'Approved', 'Verified academic transcript & income certificate'),
(3, 6, '2026-11-26', 'Pending', 'Awaiting committee verification'),
(4, 6, '2026-11-27', 'Rejected', 'Incomplete supporting income affidavit');

INSERT INTO disbursements (application_id, amount_paid, payment_date, transaction_ref, payment_mode) VALUES
(1, 50000.00, '2026-11-18', 'UTR2026SCH0001100', 'DBT'),
(2, 50000.00, '2026-11-19', 'UTR2026SCH0002101', 'NEFT'),
(3, 50000.00, '2026-11-20', 'UTR2026SCH0003102', 'RTGS'),
(7, 35000.00, '2026-11-21', 'UTR2026SCH0007103', 'UPI'),
(8, 35000.00, '2026-11-22', 'UTR2026SCH0008104', 'DBT'),
(9, 35000.00, '2026-11-23', 'UTR2026SCH0009105', 'NEFT'),
(13, 25000.00, '2026-11-24', 'UTR2026SCH0013106', 'RTGS'),
(14, 25000.00, '2026-11-25', 'UTR2026SCH0014107', 'UPI'),
(18, 30000.00, '2026-11-26', 'UTR2026SCH0018108', 'DBT'),
(19, 30000.00, '2026-11-27', 'UTR2026SCH0019109', 'NEFT');
"""
PORT = int(os.environ.get("PORT", "8000"))

SQL_HISTORY = []
HISTORY_LOCK = threading.Lock()
DB_LOCK = threading.Lock()

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}

SQL_PRESETS = {
    "keys": {
        "title": "Primary Keys, Foreign Keys & Table Relations (DDL Metadata)",
        "sql": """SELECT 'financial_profiles' AS child_table, "from" AS fk_column, "table" AS parent_table, "to" AS pk_column, on_delete
FROM pragma_foreign_key_list('financial_profiles')
UNION ALL
SELECT 'applications', "from", "table", "to", on_delete
FROM pragma_foreign_key_list('applications')
UNION ALL
SELECT 'disbursements', "from", "table", "to", on_delete
FROM pragma_foreign_key_list('disbursements');"""
    },
    "join": {
        "title": "4-Table INNER JOIN: Disbursed Scholarships Report",
        "sql": """SELECT s.roll_no, s.student_name, s.section, s.cgpa,
       sc.scheme_name, d.amount_paid, d.payment_mode, d.transaction_ref, d.payment_date
FROM disbursements d
INNER JOIN applications a ON d.application_id = a.application_id
INNER JOIN students s ON a.roll_no = s.roll_no
INNER JOIN scholarships sc ON a.scholarship_id = sc.scholarship_id
ORDER BY d.amount_paid DESC, s.cgpa DESC;"""
    },
    "aggregate": {
        "title": "Aggregate Functions (COUNT, SUM, AVG, GROUP BY, HAVING)",
        "sql": """SELECT sc.scheme_name, sc.provider_type,
       COUNT(a.application_id) AS total_applicants,
       COUNT(CASE WHEN a.status = 'Approved' THEN 1 END) AS approved_students,
       ROUND(AVG(s.cgpa), 2) AS avg_applicant_cgpa,
       COALESCE(SUM(d.amount_paid), 0) AS total_disbursed_inr
FROM scholarships sc
LEFT JOIN applications a ON sc.scholarship_id = a.scholarship_id
LEFT JOIN students s ON a.roll_no = s.roll_no
LEFT JOIN disbursements d ON a.application_id = d.application_id
GROUP BY sc.scholarship_id, sc.scheme_name, sc.provider_type
HAVING COUNT(a.application_id) >= 1
ORDER BY total_disbursed_inr DESC;"""
    },
    "subquery": {
        "title": "Nested Subquery: Above-Average CGPA Eligible Students Not Yet Funded",
        "sql": """SELECT s.roll_no, s.student_name, s.section, s.cgpa, fp.annual_family_income, fp.category
FROM students s
INNER JOIN financial_profiles fp ON s.roll_no = fp.roll_no
WHERE s.cgpa > (SELECT AVG(cgpa) FROM students)
  AND fp.annual_family_income <= 350000
  AND s.roll_no NOT IN (
      SELECT a.roll_no FROM applications a
      INNER JOIN disbursements d ON a.application_id = d.application_id
  )
ORDER BY s.cgpa DESC;"""
    },
    "section_rank": {
        "title": "Window Function (DENSE_RANK): Top 3 Scholars per Section",
        "sql": """SELECT roll_no, student_name, section, cgpa, annual_family_income, section_rank
FROM (
    SELECT s.roll_no, s.student_name, s.section, s.cgpa, fp.annual_family_income,
           DENSE_RANK() OVER (PARTITION BY s.section ORDER BY s.cgpa DESC) AS section_rank
    FROM students s
    INNER JOIN financial_profiles fp ON s.roll_no = fp.roll_no
) ranked
WHERE section_rank <= 3
ORDER BY section, section_rank;"""
    },
    "category_aid": {
        "title": "Category-Wise Financial Need & Disbursement Breakdown",
        "sql": """SELECT fp.category,
       COUNT(DISTINCT s.roll_no) AS total_students,
       ROUND(AVG(fp.annual_family_income), 0) AS avg_family_income,
       COUNT(DISTINCT a.application_id) AS applications_filed,
       COALESCE(SUM(d.amount_paid), 0) AS total_aid_received
FROM financial_profiles fp
INNER JOIN students s ON fp.roll_no = s.roll_no
LEFT JOIN applications a ON s.roll_no = a.roll_no
LEFT JOIN disbursements d ON a.application_id = d.application_id
GROUP BY fp.category
ORDER BY total_aid_received DESC;"""
    },
    "triggers": {
        "title": "Active SQL Triggers & Views Metadata (sqlite_master)",
        "sql": """SELECT type AS object_type, name AS object_name, tbl_name AS attached_table
FROM sqlite_master
WHERE type IN ('trigger', 'view')
ORDER BY type, tbl_name, name;"""
    }
}


def init_database():
    if os.path.exists(DB_PATH) and os.path.getsize(DB_PATH) > 0:
        conn = sqlite3.connect(DB_PATH)
        try:
            cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='students'")
            if cur.fetchone():
                return
        finally:
            conn.close()
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()


def get_conn():
    conn = sqlite3.connect(DB_PATH, isolation_level=None, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def record_sql(label, sql, params, duration_ms, row_count, error_msg=None):
    entry = {
        "id": int(time.time() * 1000) + random.randint(0, 999),
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "label": label,
        "sql": " ".join(sql.split()),
        "params": list(params) if params else [],
        "durationMs": round(duration_ms, 2),
        "rowCount": row_count if row_count is not None else 0,
        "error": error_msg,
    }
    with HISTORY_LOCK:
        SQL_HISTORY.insert(0, entry)
        if len(SQL_HISTORY) > 60:
            SQL_HISTORY.pop()
    return entry


def exec_query(conn, label, sql, params=(), fetch=True):
    t0 = time.perf_counter()
    try:
        cur = conn.execute(sql, params)
        if fetch:
            rows = [dict(r) for r in cur.fetchall()]
            cols = [d[0] for d in (cur.description or [])]
            rc = len(rows)
        else:
            rows = []
            cols = []
            rc = cur.rowcount
        ms = (time.perf_counter() - t0) * 1000.0
        meta = record_sql(label, sql, params, ms, rc)
        return rows, cols, cur.lastrowid, rc, meta
    except Exception as e:
        ms = (time.perf_counter() - t0) * 1000.0
        record_sql(label, sql, params, ms, 0, str(e))
        raise



def parse_request_route(raw_path):
    parsed = urlparse(raw_path)
    qs_multi = parse_qs(parsed.query)
    path = parsed.path
    if path in ("/api/index", "/api/index.py") and "__route" in qs_multi:
        route_val = qs_multi.pop("__route")[0].lstrip("/")
        path = "/api/" + route_val
    qs = {k: v[0] for k, v in qs_multi.items()}
    return path, qs


def ensure_db_ready():
    with DB_LOCK:
        init_database()


class handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def send_json(self, status, payload):
        body = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def serve_static(self, path):
        if path == "/" or path == "":
            rel = "index.html"
        else:
            rel = path.lstrip("/")
        full_path = os.path.normpath(os.path.join(PUBLIC_DIR, rel))
        if not full_path.startswith(PUBLIC_DIR) or not os.path.isfile(full_path):
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not Found")
            return
        ext = os.path.splitext(full_path)[1].lower()
        ctype = MIME_TYPES.get(ext, "application/octet-stream")
        with open(full_path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        ensure_db_ready()
        path, qs = parse_request_route(self.path)

        if not path.startswith("/api/"):
            return self.serve_static(path)

        if path == "/api/sql-log":
            with HISTORY_LOCK:
                return self.send_json(200, {"logs": list(SQL_HISTORY)})

        with DB_LOCK:
            conn = get_conn()
            try:
                if path == "/api/health":
                    rows, _, _, _, _ = exec_query(
                        conn,
                        "Database Health Check",
                        """SELECT 'college.db' AS db_name,
                                  sqlite_version() AS sql_version,
                                  (SELECT COUNT(*) FROM students) AS student_count,
                                  (SELECT COUNT(*) FROM scholarships) AS scheme_count"""
                    )
                    return self.send_json(200, {"ok": True, "info": rows[0]})

                if path == "/api/dashboard":
                    kpi_rows, _, _, _, kpi_meta = exec_query(
                        conn,
                        "Dashboard KPI Aggregation",
                        """SELECT
                            (SELECT COUNT(*) FROM students) AS total_students,
                            (SELECT ROUND(AVG(cgpa), 2) FROM students) AS avg_cgpa,
                            (SELECT COUNT(*) FROM scholarships) AS total_schemes,
                            (SELECT COALESCE(SUM(total_slots), 0) FROM scholarships) AS total_slots,
                            (SELECT COALESCE(SUM(filled_slots), 0) FROM scholarships) AS filled_slots,
                            (SELECT COUNT(*) FROM applications) AS total_applications,
                            (SELECT COUNT(*) FROM applications WHERE status = 'Pending') AS pending_applications,
                            (SELECT COUNT(*) FROM applications WHERE status = 'Approved') AS approved_applications,
                            (SELECT COUNT(*) FROM applications WHERE status = 'Rejected') AS rejected_applications,
                            (SELECT COALESCE(SUM(amount_paid), 0) FROM disbursements) AS total_disbursed,
                            (SELECT COUNT(DISTINCT roll_no) FROM vw_eligible_matches) AS eligible_students"""
                    )
                    schemes, _, _, _, _ = exec_query(
                        conn,
                        "Scheme Analytics (GROUP BY View)",
                        """SELECT scholarship_id, scheme_name, provider_type, total_slots, filled_slots,
                                  total_applications, approved_count, pending_count, total_disbursed
                           FROM vw_scheme_analytics
                           ORDER BY total_disbursed DESC, scholarship_id ASC"""
                    )
                    sections, _, _, _, _ = exec_query(
                        conn,
                        "Section Performance & Income Summary",
                        """SELECT s.section,
                                  COUNT(s.roll_no) AS student_count,
                                  ROUND(AVG(s.cgpa), 2) AS avg_cgpa,
                                  ROUND(AVG(fp.annual_family_income), 0) AS avg_income,
                                  COUNT(DISTINCT a.application_id) AS applications_count
                           FROM students s
                           LEFT JOIN financial_profiles fp ON s.roll_no = fp.roll_no
                           LEFT JOIN applications a ON s.roll_no = a.roll_no
                           GROUP BY s.section
                           ORDER BY s.section ASC"""
                    )
                    recent, _, _, _, _ = exec_query(
                        conn,
                        "Recent Disbursements (4-Table INNER JOIN)",
                        """SELECT d.disbursement_id, d.transaction_ref, d.amount_paid, d.payment_date, d.payment_mode,
                                  s.roll_no, s.student_name, sc.scheme_name
                           FROM disbursements d
                           INNER JOIN applications a ON d.application_id = a.application_id
                           INNER JOIN students s ON a.roll_no = s.roll_no
                           INNER JOIN scholarships sc ON a.scholarship_id = sc.scholarship_id
                           ORDER BY d.payment_date DESC, d.disbursement_id DESC
                           LIMIT 6"""
                    )
                    return self.send_json(200, {
                        "kpis": kpi_rows[0],
                        "schemes": schemes,
                        "sections": sections,
                        "recentDisbursements": recent,
                        "_sql": kpi_meta
                    })

                if path == "/api/students":
                    search = qs.get("search", "").strip()
                    section = qs.get("section", "").strip()
                    category = qs.get("category", "").strip()
                    conds, params = [], []
                    if search:
                        like = f"%{search}%"
                        conds.append("(s.student_name LIKE ? OR CAST(s.roll_no AS TEXT) LIKE ?)")
                        params.extend([like, like])
                    if section:
                        conds.append("s.section = ?")
                        params.append(section)
                    if category:
                        conds.append("fp.category = ?")
                        params.append(category)
                    where = ("WHERE " + " AND ".join(conds)) if conds else ""
                    rows, _, _, _, meta = exec_query(
                        conn,
                        "List Students + Financial Profiles (LEFT JOIN)",
                        f"""SELECT s.roll_no, s.student_name, s.section, s.cgpa, s.percentage,
                                   fp.profile_id, fp.annual_family_income, fp.category,
                                   fp.income_cert_no, fp.bank_account, fp.ifsc_code,
                                   (SELECT COUNT(*) FROM applications a WHERE a.roll_no = s.roll_no) AS app_count
                            FROM students s
                            LEFT JOIN financial_profiles fp ON s.roll_no = fp.roll_no
                            {where}
                            ORDER BY s.roll_no ASC""",
                        params
                    )
                    return self.send_json(200, {"students": rows, "_sql": meta})

                if path == "/api/scholarships":
                    rows, _, _, _, meta = exec_query(
                        conn,
                        "Fetch Scholarship Schemes (vw_scheme_analytics)",
                        "SELECT * FROM vw_scheme_analytics ORDER BY scholarship_id ASC"
                    )
                    return self.send_json(200, {"scholarships": rows, "_sql": meta})

                if path == "/api/eligibility":
                    sid = qs.get("scholarship_id", "").strip()
                    rno = qs.get("roll_no", "").strip()
                    sec = qs.get("section", "").strip()
                    unapp = qs.get("only_unapplied", "").strip()
                    conds, params = [], []
                    if sid:
                        conds.append("scholarship_id = ?")
                        params.append(int(sid))
                    if rno:
                        conds.append("roll_no = ?")
                        params.append(int(rno))
                    if sec:
                        conds.append("section = ?")
                        params.append(sec)
                    if unapp == "true":
                        conds.append("already_applied = 0")
                    where = ("WHERE " + " AND ".join(conds)) if conds else ""
                    rows, _, _, _, meta = exec_query(
                        conn,
                        "Auto-Eligibility Engine (Multi-Table JOIN View)",
                        f"""SELECT * FROM vw_eligible_matches
                            {where}
                            ORDER BY cgpa DESC, annual_family_income ASC
                            LIMIT 150""",
                        params
                    )
                    return self.send_json(200, {"matches": rows, "_sql": meta})

                if path == "/api/applications":
                    status = qs.get("status", "").strip()
                    search = qs.get("search", "").strip()
                    conds, params = [], []
                    if status:
                        conds.append("a.status = ?")
                        params.append(status)
                    if search:
                        like = f"%{search}%"
                        conds.append("(s.student_name LIKE ? OR sc.scheme_name LIKE ? OR CAST(s.roll_no AS TEXT) LIKE ?)")
                        params.extend([like, like, like])
                    where = ("WHERE " + " AND ".join(conds)) if conds else ""
                    rows, _, _, _, meta = exec_query(
                        conn,
                        "Applications Pipeline (5-Table JOIN)",
                        f"""SELECT a.application_id, a.roll_no, a.scholarship_id, a.applied_date, a.status, a.remarks,
                                   s.student_name, s.section, s.cgpa,
                                   fp.annual_family_income, fp.category,
                                   sc.scheme_name, sc.provider_type, sc.amount, sc.total_slots, sc.filled_slots,
                                   d.disbursement_id, d.transaction_ref, d.payment_date
                            FROM applications a
                            INNER JOIN students s ON a.roll_no = s.roll_no
                            LEFT JOIN financial_profiles fp ON s.roll_no = fp.roll_no
                            INNER JOIN scholarships sc ON a.scholarship_id = sc.scholarship_id
                            LEFT JOIN disbursements d ON a.application_id = d.application_id
                            {where}
                            ORDER BY a.application_id DESC""",
                        params
                    )
                    return self.send_json(200, {"applications": rows, "_sql": meta})

                if path == "/api/disbursements":
                    pending, _, _, _, _ = exec_query(
                        conn,
                        "Approved Applications Awaiting Payout (LEFT JOIN IS NULL)",
                        """SELECT a.application_id, a.roll_no, s.student_name, s.section,
                                  fp.bank_account, fp.ifsc_code,
                                  sc.scheme_name, sc.amount
                           FROM applications a
                           INNER JOIN students s ON a.roll_no = s.roll_no
                           INNER JOIN financial_profiles fp ON s.roll_no = fp.roll_no
                           INNER JOIN scholarships sc ON a.scholarship_id = sc.scholarship_id
                           LEFT JOIN disbursements d ON a.application_id = d.application_id
                           WHERE a.status = 'Approved' AND d.disbursement_id IS NULL
                           ORDER BY a.application_id ASC"""
                    )
                    ledger, _, _, _, meta = exec_query(
                        conn,
                        "Disbursement Ledger (5-Table INNER JOIN)",
                        """SELECT d.disbursement_id, d.application_id, d.amount_paid, d.payment_date,
                                  d.transaction_ref, d.payment_mode,
                                  s.roll_no, s.student_name, s.section,
                                  fp.bank_account, fp.ifsc_code,
                                  sc.scheme_name, sc.provider_type
                           FROM disbursements d
                           INNER JOIN applications a ON d.application_id = a.application_id
                           INNER JOIN students s ON a.roll_no = s.roll_no
                           INNER JOIN financial_profiles fp ON s.roll_no = fp.roll_no
                           INNER JOIN scholarships sc ON a.scholarship_id = sc.scholarship_id
                           ORDER BY d.payment_date DESC, d.disbursement_id DESC"""
                    )
                    return self.send_json(200, {"pendingPayouts": pending, "ledger": ledger, "_sql": meta})

                return self.send_json(404, {"error": "Endpoint not found"})
            except Exception as e:
                return self.send_json(500, {"error": str(e)})
            finally:
                conn.close()

    def do_POST(self):
        ensure_db_ready()
        path, _ = parse_request_route(self.path)
        try:
            body = self.read_json()
        except Exception:
            return self.send_json(400, {"error": "Invalid JSON body"})

        with DB_LOCK:
            conn = get_conn()
            try:
                if path == "/api/students":
                    conn.execute("BEGIN")
                    try:
                        exec_query(
                            conn,
                            "ACID Transaction: INSERT Student",
                            """INSERT INTO students (roll_no, student_name, section, cgpa, percentage)
                               VALUES (?, ?, ?, ?, ?)""",
                            (int(body["roll_no"]), body["student_name"].strip(), body["section"].strip(),
                             float(body["cgpa"]), float(body["percentage"])),
                            fetch=False
                        )
                        _, _, _, _, meta = exec_query(
                            conn,
                            "ACID Transaction: INSERT Financial Profile",
                            """INSERT INTO financial_profiles
                               (roll_no, annual_family_income, category, income_cert_no, bank_account, ifsc_code)
                               VALUES (?, ?, ?, ?, ?, ?)""",
                            (int(body["roll_no"]), float(body["annual_family_income"]), body["category"],
                             body["income_cert_no"].strip(), body["bank_account"].strip(), body["ifsc_code"].strip()),
                            fetch=False
                        )
                        conn.execute("COMMIT")
                        return self.send_json(201, {"ok": True, "_sql": meta})
                    except Exception:
                        conn.execute("ROLLBACK")
                        raise

                if path == "/api/scholarships":
                    _, _, lid, _, meta = exec_query(
                        conn,
                        "INSERT Scholarship Scheme",
                        """INSERT INTO scholarships
                           (scheme_name, provider_type, min_cgpa, max_income, amount, total_slots, deadline)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (body["scheme_name"].strip(), body["provider_type"], float(body["min_cgpa"]),
                         float(body["max_income"]), float(body["amount"]), int(body["total_slots"]), body["deadline"]),
                        fetch=False
                    )
                    return self.send_json(201, {"scholarship_id": lid, "_sql": meta})

                if path == "/api/applications":
                    roll_no = int(body["roll_no"])
                    sid = int(body["scholarship_id"])
                    remarks = (body.get("remarks") or "").strip() or "Submitted via ScholarFlow Portal"

                    rows, _, _, _, _ = exec_query(
                        conn,
                        "Eligibility Verification Check (JOIN)",
                        """SELECT s.student_name, s.cgpa, fp.annual_family_income,
                                  sc.scheme_name, sc.min_cgpa, sc.max_income
                           FROM students s
                           INNER JOIN financial_profiles fp ON s.roll_no = fp.roll_no
                           INNER JOIN scholarships sc ON sc.scholarship_id = ?
                           WHERE s.roll_no = ?""",
                        (sid, roll_no)
                    )
                    if not rows:
                        return self.send_json(400, {"error": "Student financial profile or scholarship scheme not found."})
                    r = rows[0]
                    if float(r["cgpa"]) < float(r["min_cgpa"]):
                        return self.send_json(400, {"error": f"Ineligible: Student CGPA ({r['cgpa']}) is below minimum cutoff ({r['min_cgpa']})."})
                    if float(r["annual_family_income"]) > float(r["max_income"]):
                        return self.send_json(400, {"error": f"Ineligible: Family income (₹{int(r['annual_family_income']):,}) exceeds scheme cap (₹{int(r['max_income']):,})."})

                    try:
                        _, _, lid, _, meta = exec_query(
                            conn,
                            "INSERT Scholarship Application",
                            "INSERT INTO applications (roll_no, scholarship_id, remarks) VALUES (?, ?, ?)",
                            (roll_no, sid, remarks),
                            fetch=False
                        )
                        return self.send_json(201, {"application_id": lid, "_sql": meta})
                    except sqlite3.IntegrityError as ie:
                        if "UNIQUE" in str(ie).upper():
                            return self.send_json(400, {"error": "Duplicate Blocked (UNIQUE Constraint): This student has already applied for this scholarship."})
                        raise

                if path == "/api/disbursements":
                    app_id = int(body["application_id"])
                    mode = body.get("payment_mode", "DBT")
                    ref = (body.get("transaction_ref") or "").strip() or f"UTR2026SCH{app_id:04d}{random.randint(100,999)}"
                    conn.execute("BEGIN IMMEDIATE")
                    try:
                        rows, _, _, _, _ = exec_query(
                            conn,
                            "ACID Transaction: Verify Approved Application",
                            """SELECT a.application_id, a.status, sc.amount
                               FROM applications a
                               INNER JOIN scholarships sc ON a.scholarship_id = sc.scholarship_id
                               WHERE a.application_id = ?""",
                            (app_id,)
                        )
                        if not rows:
                            raise ValueError("Application not found.")
                        if rows[0]["status"] != "Approved":
                            raise ValueError("Cannot disburse funds: Application status is not Approved.")
                        _, _, lid, _, meta = exec_query(
                            conn,
                            "ACID Transaction: INSERT Disbursement & COMMIT",
                            """INSERT INTO disbursements (application_id, amount_paid, transaction_ref, payment_mode)
                               VALUES (?, ?, ?, ?)""",
                            (app_id, rows[0]["amount"], ref, mode),
                            fetch=False
                        )
                        conn.execute("COMMIT")
                        return self.send_json(201, {"disbursement_id": lid, "transaction_ref": ref, "_sql": meta})
                    except Exception:
                        conn.execute("ROLLBACK")
                        raise

                if path == "/api/sql-lab/preset":
                    preset = SQL_PRESETS.get(body.get("key", ""))
                    if not preset:
                        return self.send_json(400, {"error": "Unknown preset query."})
                    rows, cols, _, _, meta = exec_query(conn, f"SQL Lab: {preset['title']}", preset["sql"])
                    return self.send_json(200, {
                        "title": preset["title"],
                        "sql": preset["sql"],
                        "columns": cols,
                        "rows": rows,
                        "_sql": meta
                    })

                if path == "/api/sql-lab/run":
                    raw_sql = (body.get("sql") or "").strip()
                    if not raw_sql:
                        return self.send_json(400, {"error": "Please enter a SQL query."})
                    if not re.match(r"^(SELECT|WITH|EXPLAIN|PRAGMA)\b", raw_sql, re.IGNORECASE):
                        return self.send_json(400, {"error": "SQL Lab editor runs read-only SELECT / WITH / EXPLAIN / PRAGMA queries. Use the app buttons for INSERT, UPDATE, and DELETE."})
                    rows, cols, _, _, meta = exec_query(conn, "Custom SQL Lab Query", raw_sql)
                    return self.send_json(200, {"sql": raw_sql, "columns": cols, "rows": rows, "_sql": meta})

                return self.send_json(404, {"error": "Endpoint not found"})
            except sqlite3.IntegrityError as e:
                return self.send_json(400, {"error": f"SQL Constraint Violation: {e}"})
            except Exception as e:
                return self.send_json(400, {"error": str(e)})
            finally:
                conn.close()

    def do_PUT(self):
        ensure_db_ready()
        path, _ = parse_request_route(self.path)
        try:
            body = self.read_json()
        except Exception:
            return self.send_json(400, {"error": "Invalid JSON body"})

        with DB_LOCK:
            conn = get_conn()
            try:
                m_stu = re.fullmatch(r"/api/students/(\d+)", path)
                if m_stu:
                    roll_no = int(m_stu.group(1))
                    conn.execute("BEGIN")
                    try:
                        exec_query(
                            conn,
                            "ACID Transaction: UPDATE Student",
                            """UPDATE students SET student_name = ?, section = ?, cgpa = ?, percentage = ?
                               WHERE roll_no = ?""",
                            (body["student_name"].strip(), body["section"].strip(),
                             float(body["cgpa"]), float(body["percentage"]), roll_no),
                            fetch=False
                        )
                        _, _, _, _, meta = exec_query(
                            conn,
                            "ACID Transaction: UPSERT Financial Profile",
                            """INSERT INTO financial_profiles
                               (roll_no, annual_family_income, category, income_cert_no, bank_account, ifsc_code)
                               VALUES (?, ?, ?, ?, ?, ?)
                               ON CONFLICT(roll_no) DO UPDATE SET
                                   annual_family_income = excluded.annual_family_income,
                                   category = excluded.category,
                                   income_cert_no = excluded.income_cert_no,
                                   bank_account = excluded.bank_account,
                                   ifsc_code = excluded.ifsc_code""",
                            (roll_no, float(body["annual_family_income"]), body["category"],
                             body["income_cert_no"].strip(), body["bank_account"].strip(), body["ifsc_code"].strip()),
                            fetch=False
                        )
                        conn.execute("COMMIT")
                        return self.send_json(200, {"ok": True, "_sql": meta})
                    except Exception:
                        conn.execute("ROLLBACK")
                        raise

                m_sc = re.fullmatch(r"/api/scholarships/(\d+)", path)
                if m_sc:
                    sid = int(m_sc.group(1))
                    _, _, _, rc, meta = exec_query(
                        conn,
                        "UPDATE Scholarship Scheme",
                        """UPDATE scholarships
                           SET scheme_name = ?, provider_type = ?, min_cgpa = ?,
                               max_income = ?, amount = ?, total_slots = ?, deadline = ?
                           WHERE scholarship_id = ?""",
                        (body["scheme_name"].strip(), body["provider_type"], float(body["min_cgpa"]),
                         float(body["max_income"]), float(body["amount"]), int(body["total_slots"]),
                         body["deadline"], sid),
                        fetch=False
                    )
                    if rc == 0:
                        return self.send_json(404, {"error": "Scholarship not found"})
                    return self.send_json(200, {"ok": True, "_sql": meta})

                return self.send_json(404, {"error": "Endpoint not found"})
            except Exception as e:
                return self.send_json(400, {"error": str(e)})
            finally:
                conn.close()

    def do_PATCH(self):
        ensure_db_ready()
        path, _ = parse_request_route(self.path)
        try:
            body = self.read_json()
        except Exception:
            return self.send_json(400, {"error": "Invalid JSON body"})

        with DB_LOCK:
            conn = get_conn()
            try:
                m_app = re.fullmatch(r"/api/applications/(\d+)/status", path)
                if m_app:
                    app_id = int(m_app.group(1))
                    status = body["status"]
                    remarks = body.get("remarks")
                    _, _, _, rc, meta = exec_query(
                        conn,
                        f"UPDATE Application Status -> {status} (Fires Slot Trigger)",
                        """UPDATE applications
                           SET status = ?, remarks = COALESCE(?, remarks)
                           WHERE application_id = ?""",
                        (status, remarks, app_id),
                        fetch=False
                    )
                    if rc == 0:
                        return self.send_json(404, {"error": "Application not found"})
                    return self.send_json(200, {"ok": True, "_sql": meta})
                return self.send_json(404, {"error": "Endpoint not found"})
            except Exception as e:
                return self.send_json(400, {"error": str(e)})
            finally:
                conn.close()

    def do_DELETE(self):
        ensure_db_ready()
        path, _ = parse_request_route(self.path)

        with DB_LOCK:
            conn = get_conn()
            try:
                m_stu = re.fullmatch(r"/api/students/(\d+)", path)
                if m_stu:
                    roll_no = int(m_stu.group(1))
                    _, _, _, rc, meta = exec_query(
                        conn,
                        "DELETE Student (ON DELETE CASCADE)",
                        "DELETE FROM students WHERE roll_no = ?",
                        (roll_no,),
                        fetch=False
                    )
                    if rc == 0:
                        return self.send_json(404, {"error": "Student not found"})
                    return self.send_json(200, {"deleted_roll_no": roll_no, "_sql": meta})

                m_sc = re.fullmatch(r"/api/scholarships/(\d+)", path)
                if m_sc:
                    sid = int(m_sc.group(1))
                    _, _, _, rc, meta = exec_query(
                        conn,
                        "DELETE Scholarship Scheme",
                        "DELETE FROM scholarships WHERE scholarship_id = ?",
                        (sid,),
                        fetch=False
                    )
                    if rc == 0:
                        return self.send_json(404, {"error": "Scholarship not found"})
                    return self.send_json(200, {"deleted_scholarship_id": sid, "_sql": meta})

                m_app = re.fullmatch(r"/api/applications/(\d+)", path)
                if m_app:
                    app_id = int(m_app.group(1))
                    _, _, _, rc, meta = exec_query(
                        conn,
                        "DELETE Application (Fires Slot Sync Trigger)",
                        "DELETE FROM applications WHERE application_id = ?",
                        (app_id,),
                        fetch=False
                    )
                    if rc == 0:
                        return self.send_json(404, {"error": "Application not found"})
                    return self.send_json(200, {"deleted_application_id": app_id, "_sql": meta})

                return self.send_json(404, {"error": "Endpoint not found"})
            except Exception as e:
                return self.send_json(400, {"error": str(e)})
            finally:
                conn.close()


def main():
    init_database()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    url = f"http://localhost:{PORT}"
    print("\n===========================================================")
    print("  ScholarFlow DBMS - Student Scholarship Management System")
    print("  B.Tech CSE Group 8 (Roll 57-64) | Zero-Setup SQLite Engine")
    print(f"  Database File : {DB_PATH}")
    print(f"  Running At    : {url}")
    print("  Press Ctrl+C to stop the server.")
    print("===========================================================\n")
    if os.environ.get("NO_BROWSER") != "1":
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
        server.server_close()


if __name__ == "__main__":
    main()
