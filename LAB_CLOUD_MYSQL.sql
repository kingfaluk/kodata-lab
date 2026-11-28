-- KODATA LAB cloud schema - MySQL 8 / MariaDB 10.5+
-- Existing cloud tables intentionally NOT created:
--   staff(id BIGINT UNSIGNED)
--   patients(id BIGINT UNSIGNED)
-- Change those two FK targets below if your actual table names differ.

SET NAMES utf8mb4;
SET time_zone = '+03:00';
SET FOREIGN_KEY_CHECKS = 0;

CREATE TABLE IF NOT EXISTS lab_organizations (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(190) NOT NULL,
    logo VARCHAR(500) NULL,
    email VARCHAR(190) NULL,
    phone VARCHAR(50) NULL,
    website VARCHAR(190) NULL,
    address TEXT NULL,
    lab_reg_no VARCHAR(100) NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_report_settings (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    technician_name VARCHAR(190) NULL,
    technician_title VARCHAR(190) NULL DEFAULT 'Laboratory In-Charge',
    signature_image VARCHAR(500) NULL,
    stamp_image VARCHAR(500) NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_test_categories (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(190) NOT NULL UNIQUE,
    description TEXT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    sort_order INT NOT NULL DEFAULT 0,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_tests (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    test_name VARCHAR(190) NOT NULL,
    category_id BIGINT UNSIGNED NULL,
    sample_type VARCHAR(100) NULL,
    description TEXT NULL,
    price DECIMAL(15,2) NOT NULL DEFAULT 0,
    category_legacy VARCHAR(190) NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP NULL,
    INDEX idx_lab_tests_category (category_id),
    INDEX idx_lab_tests_name (test_name),
    CONSTRAINT fk_lab_tests_category
        FOREIGN KEY (category_id) REFERENCES lab_test_categories(id)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_test_components (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    test_id BIGINT UNSIGNED NOT NULL,
    component_name VARCHAR(190) NOT NULL,
    unit VARCHAR(100) NULL,
    reference_min DECIMAL(15,4) NULL,
    reference_max DECIMAL(15,4) NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP NULL,
    INDEX idx_lab_components_test (test_id),
    CONSTRAINT fk_lab_components_test
        FOREIGN KEY (test_id) REFERENCES lab_tests(id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_inventory_items (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(190) NOT NULL,
    description TEXT NULL,
    category VARCHAR(120) NULL,
    unit VARCHAR(50) NOT NULL,
    unit_cost DECIMAL(15,2) NOT NULL DEFAULT 0,
    quantity_in_stock DECIMAL(15,4) NOT NULL DEFAULT 0,
    reorder_level DECIMAL(15,4) NOT NULL DEFAULT 0,
    supplier VARCHAR(190) NULL,
    batch_number VARCHAR(100) NULL,
    expiry_date DATE NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP NULL,
    INDEX idx_lab_inventory_name (name),
    INDEX idx_lab_inventory_expiry (expiry_date),
    INDEX idx_lab_inventory_active (is_active, deleted_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_test_inventory_defaults (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    test_id BIGINT UNSIGNED NOT NULL,
    inventory_item_id BIGINT UNSIGNED NOT NULL,
    quantity_used DECIMAL(15,4) NOT NULL DEFAULT 1,
    notes TEXT NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_lab_test_inventory (test_id, inventory_item_id),
    CONSTRAINT fk_lab_default_test
        FOREIGN KEY (test_id) REFERENCES lab_tests(id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_lab_default_inventory
        FOREIGN KEY (inventory_item_id) REFERENCES lab_inventory_items(id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_test_orders (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    patient_id BIGINT UNSIGNED NOT NULL,
    staff_id BIGINT UNSIGNED NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'Ordered/Awaiting Payment',
    order_date TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    payment_authorized TINYINT(1) NOT NULL DEFAULT 0,
    authorization_reason TEXT NULL,
    authorized_by BIGINT UNSIGNED NULL,
    authorized_at TIMESTAMP NULL,
    results_entered_by BIGINT UNSIGNED NULL,
    results_entered_at TIMESTAMP NULL,
    verified_by BIGINT UNSIGNED NULL,
    verified_at TIMESTAMP NULL,
    released_at TIMESTAMP NULL,
    cancel_reason TEXT NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP NULL,
    INDEX idx_lab_orders_patient (patient_id),
    INDEX idx_lab_orders_staff (staff_id),
    INDEX idx_lab_orders_status_date (status, order_date),
    CONSTRAINT fk_lab_orders_patient
        FOREIGN KEY (patient_id) REFERENCES patients(id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_lab_orders_staff
        FOREIGN KEY (staff_id) REFERENCES staff(id)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_order_specimens (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    order_id BIGINT UNSIGNED NOT NULL,
    accession_number VARCHAR(100) NOT NULL UNIQUE,
    sample_type VARCHAR(190) NULL,
    container_type VARCHAR(100) NULL,
    collected_by BIGINT UNSIGNED NULL,
    collected_at TIMESTAMP NULL,
    received_by BIGINT UNSIGNED NULL,
    received_at TIMESTAMP NULL,
    `condition` VARCHAR(100) NULL DEFAULT 'Acceptable',
    status VARCHAR(50) NOT NULL DEFAULT 'Collected',
    rejection_reason TEXT NULL,
    recollection_notes TEXT NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_lab_specimen_order FOREIGN KEY (order_id)
        REFERENCES lab_test_orders(id) ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_result_items (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    order_id BIGINT UNSIGNED NOT NULL,
    component_id BIGINT UNSIGNED NOT NULL,
    result_value TEXT NULL,
    unit VARCHAR(100) NULL,
    reference_min DECIMAL(15,4) NULL,
    reference_max DECIMAL(15,4) NULL,
    flag VARCHAR(50) NULL,
    remarks TEXT NULL,
    recorded_by BIGINT UNSIGNED NULL,
    recorded_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_lab_results_order (order_id),
    INDEX idx_lab_results_component (component_id),
    CONSTRAINT fk_lab_results_order
        FOREIGN KEY (order_id) REFERENCES lab_test_orders(id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_lab_results_component
        FOREIGN KEY (component_id) REFERENCES lab_test_components(id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_order_inventory_usage (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    order_id BIGINT UNSIGNED NOT NULL,
    inventory_item_id BIGINT UNSIGNED NOT NULL,
    quantity_used DECIMAL(15,4) NOT NULL DEFAULT 1,
    unit_cost_at_use DECIMAL(15,2) NOT NULL DEFAULT 0,
    notes TEXT NULL,
    recorded_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_lab_usage_order (order_id),
    INDEX idx_lab_usage_inventory (inventory_item_id),
    CONSTRAINT fk_lab_usage_order
        FOREIGN KEY (order_id) REFERENCES lab_test_orders(id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_lab_usage_inventory
        FOREIGN KEY (inventory_item_id) REFERENCES lab_inventory_items(id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_inventory_movements (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    item_id BIGINT UNSIGNED NOT NULL,
    movement_type ENUM('opening','stock_in','adjustment','usage','expired','damaged','return')
        NOT NULL,
    quantity DECIMAL(15,4) NOT NULL,
    balance_after DECIMAL(15,4) NOT NULL,
    reference_type VARCHAR(100) NULL,
    reference_id BIGINT UNSIGNED NULL,
    staff_id BIGINT UNSIGNED NULL,
    notes TEXT NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_lab_movements_item_date (item_id, created_at),
    INDEX idx_lab_movements_staff (staff_id),
    CONSTRAINT fk_lab_movements_item
        FOREIGN KEY (item_id) REFERENCES lab_inventory_items(id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_lab_movements_staff
        FOREIGN KEY (staff_id) REFERENCES staff(id)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_payments (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    order_id BIGINT UNSIGNED NOT NULL,
    patient_id BIGINT UNSIGNED NOT NULL,
    amount DECIMAL(15,2) NOT NULL,
    balance DECIMAL(15,2) NOT NULL DEFAULT 0,
    method VARCHAR(50) NOT NULL DEFAULT 'Cash',
    reference VARCHAR(190) NULL,
    received_by BIGINT UNSIGNED NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'Paid',
    paid_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP NULL,
    INDEX idx_lab_payments_order (order_id),
    INDEX idx_lab_payments_patient (patient_id),
    INDEX idx_lab_payments_date (paid_at),
    CONSTRAINT fk_lab_payments_order
        FOREIGN KEY (order_id) REFERENCES lab_test_orders(id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_lab_payments_patient
        FOREIGN KEY (patient_id) REFERENCES patients(id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_chart_of_accounts (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(30) NOT NULL UNIQUE,
    name VARCHAR(190) NOT NULL,
    account_type ENUM('asset','liability','equity','revenue','expense') NOT NULL,
    normal_balance ENUM('debit','credit') NOT NULL,
    is_system TINYINT(1) NOT NULL DEFAULT 0,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    parent_id BIGINT UNSIGNED NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_lab_accounts_parent
        FOREIGN KEY (parent_id) REFERENCES lab_chart_of_accounts(id)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_journal_entries (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    entry_date DATE NOT NULL,
    reference VARCHAR(100) NULL,
    description TEXT NOT NULL,
    source_type VARCHAR(50) NOT NULL,
    source_id BIGINT UNSIGNED NULL,
    is_posted TINYINT(1) NOT NULL DEFAULT 1,
    created_by BIGINT UNSIGNED NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_lab_journal_date (entry_date),
    CONSTRAINT fk_lab_journal_staff
        FOREIGN KEY (created_by) REFERENCES staff(id)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_journal_lines (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    journal_entry_id BIGINT UNSIGNED NOT NULL,
    account_id BIGINT UNSIGNED NOT NULL,
    debit DECIMAL(15,2) NOT NULL DEFAULT 0,
    credit DECIMAL(15,2) NOT NULL DEFAULT 0,
    memo TEXT NULL,
    INDEX idx_lab_lines_entry (journal_entry_id),
    INDEX idx_lab_lines_account (account_id),
    CONSTRAINT fk_lab_lines_entry
        FOREIGN KEY (journal_entry_id) REFERENCES lab_journal_entries(id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_lab_lines_account
        FOREIGN KEY (account_id) REFERENCES lab_chart_of_accounts(id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_expenses (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    expense_date DATE NOT NULL,
    account_id BIGINT UNSIGNED NOT NULL,
    amount DECIMAL(15,2) NOT NULL,
    description TEXT NOT NULL,
    payment_method VARCHAR(50) NOT NULL DEFAULT 'cash',
    paid_by BIGINT UNSIGNED NULL,
    journal_entry_id BIGINT UNSIGNED NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_lab_expenses_date (expense_date),
    CONSTRAINT fk_lab_expenses_account
        FOREIGN KEY (account_id) REFERENCES lab_chart_of_accounts(id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_lab_expenses_staff
        FOREIGN KEY (paid_by) REFERENCES staff(id)
        ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT fk_lab_expenses_journal
        FOREIGN KEY (journal_entry_id) REFERENCES lab_journal_entries(id)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_reconciliations (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    recon_date DATE NOT NULL UNIQUE,
    expected_cash DECIMAL(15,2) NOT NULL DEFAULT 0,
    actual_cash DECIMAL(15,2) NOT NULL DEFAULT 0,
    variance DECIMAL(15,2) NOT NULL DEFAULT 0,
    notes TEXT NULL,
    reconciled_by BIGINT UNSIGNED NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_lab_reconciliation_staff
        FOREIGN KEY (reconciled_by) REFERENCES staff(id)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_payroll_profiles (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    staff_id BIGINT UNSIGNED NOT NULL UNIQUE,
    base_salary DECIMAL(15,2) NOT NULL DEFAULT 0,
    allowance DECIMAL(15,2) NOT NULL DEFAULT 0,
    deduction DECIMAL(15,2) NOT NULL DEFAULT 0,
    currency CHAR(3) NOT NULL DEFAULT 'UGX',
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_lab_payroll_profile_staff
        FOREIGN KEY (staff_id) REFERENCES staff(id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_payroll_runs (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    period CHAR(7) NOT NULL UNIQUE COMMENT 'YYYY-MM',
    status VARCHAR(50) NOT NULL DEFAULT 'Draft',
    total_gross DECIMAL(15,2) NOT NULL DEFAULT 0,
    total_net DECIMAL(15,2) NOT NULL DEFAULT 0,
    created_by BIGINT UNSIGNED NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_lab_payroll_run_staff
        FOREIGN KEY (created_by) REFERENCES staff(id)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_payroll_items (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    payroll_run_id BIGINT UNSIGNED NOT NULL,
    staff_id BIGINT UNSIGNED NOT NULL,
    base_salary DECIMAL(15,2) NOT NULL DEFAULT 0,
    allowance DECIMAL(15,2) NOT NULL DEFAULT 0,
    deduction DECIMAL(15,2) NOT NULL DEFAULT 0,
    gross_pay DECIMAL(15,2) NOT NULL DEFAULT 0,
    net_pay DECIMAL(15,2) NOT NULL DEFAULT 0,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_lab_payroll_staff (payroll_run_id, staff_id),
    CONSTRAINT fk_lab_payroll_item_run
        FOREIGN KEY (payroll_run_id) REFERENCES lab_payroll_runs(id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_lab_payroll_item_staff
        FOREIGN KEY (staff_id) REFERENCES staff(id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS lab_system_meta (
    meta_key VARCHAR(190) PRIMARY KEY,
    meta_value LONGTEXT NULL,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

DROP TRIGGER IF EXISTS trg_lab_inventory_quantity;
DELIMITER $$
CREATE TRIGGER trg_lab_inventory_quantity
AFTER UPDATE ON lab_inventory_items
FOR EACH ROW
BEGIN
    IF NEW.quantity_in_stock <> OLD.quantity_in_stock THEN
        INSERT INTO lab_inventory_movements
            (item_id, movement_type, quantity, balance_after, notes)
        VALUES
            (
                NEW.id,
                IF(NEW.quantity_in_stock > OLD.quantity_in_stock, 'stock_in', 'usage'),
                ABS(NEW.quantity_in_stock - OLD.quantity_in_stock),
                NEW.quantity_in_stock,
                'Automatic stock movement'
            );
    END IF;
END$$
DELIMITER ;

INSERT INTO lab_report_settings
    (id, technician_title)
VALUES
    (1, 'Laboratory In-Charge')
ON DUPLICATE KEY UPDATE technician_title = technician_title;

SET FOREIGN_KEY_CHECKS = 1;
