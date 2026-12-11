-- Unified Normalized SQLite Schema for Medicine-Check backend_v2
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS data_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_path TEXT,
    source_url TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS manufacturers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    normalized_name TEXT NOT NULL,
    address TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ingredients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_name TEXT UNIQUE NOT NULL,
    normalized_key TEXT NOT NULL,
    intended_use TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS medicines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dedup_key TEXT UNIQUE NOT NULL,
    external_dataset_id TEXT,
    brand_name TEXT NOT NULL,
    normalized_brand TEXT NOT NULL,
    generic_name TEXT,
    active_ingredients TEXT,
    strength_summary TEXT,
    dosage_form TEXT,
    route TEXT,
    release_type TEXT,
    manufacturer_id INTEGER REFERENCES manufacturers(id),
    manufacturer_name TEXT,
    pack_size TEXT,
    price_inr TEXT,
    is_discontinued INTEGER NOT NULL DEFAULT 0,
    product_type TEXT,
    verification_status TEXT NOT NULL DEFAULT 'UNVERIFIED',
    verified INTEGER NOT NULL DEFAULT 0,
    source_id INTEGER REFERENCES data_sources(id),
    source_name TEXT,
    has_conflict INTEGER NOT NULL DEFAULT 0,
    conflict_notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS medicine_compositions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    medicine_id INTEGER NOT NULL REFERENCES medicines(id) ON DELETE CASCADE,
    ingredient_id INTEGER REFERENCES ingredients(id),
    ingredient_name TEXT NOT NULL,
    normalized_ingredient TEXT NOT NULL,
    strength_value TEXT,
    strength_unit TEXT,
    strength_text TEXT,
    position INTEGER NOT NULL DEFAULT 1,
    UNIQUE(medicine_id, normalized_ingredient, position)
);

CREATE TABLE IF NOT EXISTS medicine_aliases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    medicine_id INTEGER REFERENCES medicines(id) ON DELETE CASCADE,
    alias_name TEXT NOT NULL,
    normalized_alias TEXT NOT NULL,
    canonical_name TEXT NOT NULL,
    alias_type TEXT NOT NULL DEFAULT 'synonym',
    source TEXT,
    UNIQUE(normalized_alias, canonical_name, alias_type)
);

CREATE TABLE IF NOT EXISTS medicine_information (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    medicine_id INTEGER UNIQUE NOT NULL REFERENCES medicines(id) ON DELETE CASCADE,
    product_identifier TEXT,
    approved_uses TEXT,
    common_side_effects TEXT,
    warnings TEXT,
    contraindications TEXT,
    interactions TEXT,
    storage_information TEXT,
    prescription_category TEXT,
    source_name TEXT,
    source_url TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS import_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_name TEXT NOT NULL,
    filename TEXT,
    records_total INTEGER NOT NULL DEFAULT 0,
    records_created INTEGER NOT NULL DEFAULT 0,
    records_skipped INTEGER NOT NULL DEFAULT 0,
    records_rejected INTEGER NOT NULL DEFAULT 0,
    conflict_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    backup_path TEXT,
    reconciliation_json TEXT,
    actor TEXT NOT NULL DEFAULT 'system',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS import_history_rows (
    import_id INTEGER NOT NULL REFERENCES import_history(id) ON DELETE CASCADE,
    medicine_id INTEGER NOT NULL REFERENCES medicines(id) ON DELETE CASCADE,
    PRIMARY KEY (import_id, medicine_id)
);

CREATE TABLE IF NOT EXISTS package_screenings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id TEXT NOT NULL,
    status TEXT NOT NULL,
    category_code TEXT,
    brand_name TEXT,
    matched_medicine_id INTEGER REFERENCES medicines(id) ON DELETE SET NULL,
    expiry_status TEXT,
    confidence REAL DEFAULT 0.0,
    ocr_text TEXT,
    result_json TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prescription_verifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'single',
    overall_verdict TEXT NOT NULL,
    overall_reason TEXT,
    total_prescribed INTEGER NOT NULL DEFAULT 0,
    total_packages INTEGER NOT NULL DEFAULT 0,
    matched_count INTEGER NOT NULL DEFAULT 0,
    mismatched_count INTEGER NOT NULL DEFAULT 0,
    unverified_count INTEGER NOT NULL DEFAULT 0,
    prescription_confidence REAL DEFAULT 0.0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS verification_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    verification_id INTEGER NOT NULL REFERENCES prescription_verifications(id) ON DELETE CASCADE,
    rx_item_name TEXT,
    rx_strength TEXT,
    package_brand TEXT,
    package_strength TEXT,
    verdict TEXT NOT NULL,
    reason TEXT,
    expiry_status TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS admins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'admin',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    target_type TEXT,
    target_id TEXT,
    details TEXT,
    outcome TEXT NOT NULL DEFAULT 'SUCCESS',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_by TEXT,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_medicines_norm_brand ON medicines(normalized_brand);
CREATE INDEX IF NOT EXISTS idx_medicines_brand_lower ON medicines(LOWER(brand_name));
CREATE INDEX IF NOT EXISTS idx_medicines_generic ON medicines(LOWER(generic_name));
CREATE INDEX IF NOT EXISTS idx_medicines_ingredients ON medicines(LOWER(active_ingredients));
CREATE INDEX IF NOT EXISTS idx_medicines_manufacturer ON medicines(LOWER(manufacturer_name));
CREATE INDEX IF NOT EXISTS idx_medicines_form ON medicines(LOWER(dosage_form));
CREATE INDEX IF NOT EXISTS idx_medicines_verified ON medicines(verified);
CREATE INDEX IF NOT EXISTS idx_compositions_med_id ON medicine_compositions(medicine_id);
CREATE INDEX IF NOT EXISTS idx_compositions_norm_ing ON medicine_compositions(normalized_ingredient);
CREATE INDEX IF NOT EXISTS idx_aliases_norm ON medicine_aliases(normalized_alias);
CREATE INDEX IF NOT EXISTS idx_screenings_created ON package_screenings(created_at);
CREATE INDEX IF NOT EXISTS idx_rx_created ON prescription_verifications(created_at);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at);
