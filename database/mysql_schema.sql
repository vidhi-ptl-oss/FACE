-- MNC Enterprise MySQL Schema for VisionAttend AI v2.1
CREATE DATABASE IF NOT EXISTS visionattend_mnc
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE visionattend_mnc;

CREATE TABLE IF NOT EXISTS admins (
    admin_id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(60) NOT NULL UNIQUE,
    full_name VARCHAR(120) NOT NULL DEFAULT 'System Administrator',
    email VARCHAR(160) DEFAULT '',
    role VARCHAR(30) NOT NULL DEFAULT 'HR_ADMIN',
    password_hash VARCHAR(255) NOT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    failed_attempts INT NOT NULL DEFAULT 0,
    locked_until VARCHAR(32) DEFAULT '',
    last_login VARCHAR(32) DEFAULT '',
    created_at VARCHAR(32) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS shifts (
    shift_id INT AUTO_INCREMENT PRIMARY KEY,
    shift_name VARCHAR(80) NOT NULL UNIQUE,
    start_time VARCHAR(8) NOT NULL,
    end_time VARCHAR(8) NOT NULL,
    grace_minutes INT NOT NULL DEFAULT 15,
    full_day_hours DOUBLE NOT NULL DEFAULT 8.0,
    half_day_hours DOUBLE NOT NULL DEFAULT 4.0,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at VARCHAR(32) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS users (
    user_id VARCHAR(32) PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(160) DEFAULT '',
    department VARCHAR(100) NOT NULL,
    course VARCHAR(100) NOT NULL,
    branch VARCHAR(100) NOT NULL DEFAULT 'Ahmedabad HQ',
    shift_id INT NULL,
    contact_number VARCHAR(30) DEFAULT '',
    date_of_joining VARCHAR(10) DEFAULT '',
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    face_dataset_path VARCHAR(255) DEFAULT '',
    created_at VARCHAR(32) NOT NULL,
    updated_at VARCHAR(32) NOT NULL,
    INDEX idx_users_department (department),
    INDEX idx_users_branch (branch),
    CONSTRAINT fk_users_shift FOREIGN KEY (shift_id) REFERENCES shifts(shift_id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS attendance (
    attendance_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    name VARCHAR(120) NOT NULL,
    branch VARCHAR(100) DEFAULT '',
    shift_name VARCHAR(80) DEFAULT '',
    date VARCHAR(10) NOT NULL,
    check_in_time VARCHAR(12) NOT NULL,
    check_out_time VARCHAR(12) DEFAULT '',
    worked_hours DOUBLE DEFAULT 0.0,
    overtime_hours DOUBLE DEFAULT 0.0,
    status VARCHAR(24) NOT NULL DEFAULT 'Present',
    confidence DOUBLE DEFAULT 0.0,
    source VARCHAR(40) NOT NULL DEFAULT 'Biometric-LBPH',
    notes VARCHAR(255) DEFAULT '',
    UNIQUE KEY uq_attendance_user_date (user_id, date),
    INDEX idx_attendance_date (date),
    CONSTRAINT fk_attendance_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS holidays (
    holiday_id INT AUTO_INCREMENT PRIMARY KEY,
    holiday_date VARCHAR(10) NOT NULL UNIQUE,
    title VARCHAR(120) NOT NULL,
    branch VARCHAR(100) NOT NULL DEFAULT 'All Branches',
    created_at VARCHAR(32) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS leave_requests (
    leave_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id VARCHAR(32) NOT NULL,
    leave_type VARCHAR(60) NOT NULL,
    start_date VARCHAR(10) NOT NULL,
    end_date VARCHAR(10) NOT NULL,
    reason VARCHAR(255) DEFAULT '',
    status VARCHAR(20) NOT NULL DEFAULT 'Pending',
    approved_by VARCHAR(60) DEFAULT '',
    created_at VARCHAR(32) NOT NULL,
    updated_at VARCHAR(32) NOT NULL,
    INDEX idx_leaves_dates (start_date, end_date),
    CONSTRAINT fk_leaves_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS app_settings (
    setting_key VARCHAR(80) PRIMARY KEY,
    setting_value TEXT NOT NULL,
    updated_at VARCHAR(32) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS audit_logs (
    log_id INT AUTO_INCREMENT PRIMARY KEY,
    admin_username VARCHAR(60) NOT NULL,
    role VARCHAR(30) DEFAULT '',
    action VARCHAR(80) NOT NULL,
    entity VARCHAR(80) DEFAULT '',
    details TEXT,
    created_at VARCHAR(32) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
