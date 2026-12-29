"""
SQLite-backed Local Development Store mirroring the complete 21-table OfficeOps AI schema.
Used ONLY when SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY are not configured.
Provides real ACID transactions, real SQL queries, idempotency, offline detection,
and identical seed data to database/seed.sql.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from typing import Any

from app.utils.helpers import new_uuid, utcnow_iso

_LOCK = threading.RLock()


class LocalStore:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        with _LOCK, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS departments (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    code TEXT NOT NULL UNIQUE,
                    description TEXT,
                    head_name TEXT,
                    email TEXT,
                    sla_hours INTEGER NOT NULL DEFAULT 24,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS profiles (
                    id TEXT PRIMARY KEY,
                    auth_user_id TEXT UNIQUE,
                    email TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'employee',
                    preferred_language TEXT NOT NULL DEFAULT 'auto',
                    avatar_initials TEXT,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS employees (
                    id TEXT PRIMARY KEY,
                    employee_code TEXT NOT NULL UNIQUE,
                    profile_id TEXT REFERENCES profiles(id),
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    department_id TEXT REFERENCES departments(id),
                    designation TEXT NOT NULL,
                    joining_date TEXT NOT NULL,
                    manager_id TEXT REFERENCES employees(id),
                    phone TEXT,
                    location TEXT DEFAULT 'Hyderabad HQ',
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS technicians (
                    id TEXT PRIMARY KEY,
                    employee_id TEXT NOT NULL UNIQUE REFERENCES employees(id),
                    skills TEXT NOT NULL DEFAULT '["general"]',
                    specialization TEXT NOT NULL DEFAULT 'General IT',
                    is_available INTEGER NOT NULL DEFAULT 1,
                    max_active_tickets INTEGER NOT NULL DEFAULT 6,
                    current_workload INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS assets (
                    id TEXT PRIMARY KEY,
                    asset_tag TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    brand TEXT,
                    model TEXT,
                    serial_number TEXT UNIQUE,
                    status TEXT NOT NULL DEFAULT 'available',
                    assigned_employee_id TEXT REFERENCES employees(id),
                    purchase_date TEXT,
                    warranty_expiry TEXT,
                    specs TEXT,
                    notes TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS inventory (
                    id TEXT PRIMARY KEY,
                    sku TEXT NOT NULL UNIQUE,
                    item_name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    quantity INTEGER NOT NULL CHECK (quantity >= 0) DEFAULT 0,
                    min_stock_level INTEGER NOT NULL DEFAULT 2,
                    unit TEXT NOT NULL DEFAULT 'units',
                    unit_cost_inr REAL DEFAULT 0,
                    location TEXT DEFAULT 'Central IT Store',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS devices (
                    id TEXT PRIMARY KEY,
                    device_identifier TEXT NOT NULL UNIQUE,
                    hostname TEXT NOT NULL,
                    asset_id TEXT REFERENCES assets(id),
                    assigned_employee_id TEXT REFERENCES employees(id),
                    os_info TEXT,
                    cpu_percent REAL DEFAULT 0,
                    ram_percent REAL DEFAULT 0,
                    disk_percent REAL DEFAULT 0,
                    available_memory_gb REAL DEFAULT 0,
                    network_connected INTEGER NOT NULL DEFAULT 1,
                    health_status TEXT NOT NULL DEFAULT 'offline',
                    last_heartbeat TEXT,
                    is_real_agent INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS device_heartbeats (
                    id TEXT PRIMARY KEY,
                    device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
                    cpu_percent REAL NOT NULL,
                    ram_percent REAL NOT NULL,
                    disk_percent REAL NOT NULL,
                    available_memory_gb REAL,
                    network_connected INTEGER NOT NULL DEFAULT 1,
                    health_status TEXT NOT NULL,
                    recorded_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tickets (
                    id TEXT PRIMARY KEY,
                    ticket_number TEXT NOT NULL UNIQUE,
                    employee_id TEXT NOT NULL REFERENCES employees(id),
                    department_id TEXT REFERENCES departments(id),
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    category TEXT NOT NULL,
                    priority TEXT NOT NULL DEFAULT 'medium',
                    assigned_technician_id TEXT REFERENCES technicians(id),
                    device_id TEXT REFERENCES devices(id),
                    status TEXT NOT NULL DEFAULT 'open',
                    resolution_notes TEXT,
                    source TEXT NOT NULL DEFAULT 'voice_agent',
                    idempotency_key TEXT UNIQUE,
                    resolved_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ticket_comments (
                    id TEXT PRIMARY KEY,
                    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
                    author_employee_id TEXT REFERENCES employees(id),
                    author_name TEXT NOT NULL,
                    body TEXT NOT NULL,
                    is_internal INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS asset_allocations (
                    id TEXT PRIMARY KEY,
                    asset_id TEXT NOT NULL REFERENCES assets(id),
                    employee_id TEXT NOT NULL REFERENCES employees(id),
                    allocated_by_employee_id TEXT REFERENCES employees(id),
                    allocated_at TEXT NOT NULL,
                    returned_at TEXT,
                    status TEXT NOT NULL DEFAULT 'requested',
                    notes TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS onboarding (
                    id TEXT PRIMARY KEY,
                    onboarding_code TEXT NOT NULL UNIQUE,
                    employee_id TEXT REFERENCES employees(id),
                    candidate_name TEXT NOT NULL,
                    candidate_email TEXT,
                    department_id TEXT REFERENCES departments(id),
                    designation TEXT NOT NULL DEFAULT 'Software Developer',
                    joining_date TEXT NOT NULL,
                    created_by_employee_id TEXT REFERENCES employees(id),
                    status TEXT NOT NULL DEFAULT 'planned',
                    progress_percent INTEGER NOT NULL DEFAULT 0,
                    laptop_allocated INTEGER NOT NULL DEFAULT 0,
                    notes TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS onboarding_tasks (
                    id TEXT PRIMARY KEY,
                    onboarding_id TEXT NOT NULL REFERENCES onboarding(id) ON DELETE CASCADE,
                    task_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    owner_department TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    due_date TEXT,
                    notes TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS software_access_requests (
                    id TEXT PRIMARY KEY,
                    employee_id TEXT REFERENCES employees(id),
                    onboarding_id TEXT REFERENCES onboarding(id),
                    software_name TEXT NOT NULL,
                    access_level TEXT NOT NULL DEFAULT 'standard',
                    justification TEXT,
                    status TEXT NOT NULL DEFAULT 'pending',
                    requested_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS purchase_requests (
                    id TEXT PRIMARY KEY,
                    pr_number TEXT NOT NULL UNIQUE,
                    inventory_item_id TEXT REFERENCES inventory(id),
                    item_name TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'laptop',
                    quantity INTEGER NOT NULL,
                    estimated_cost_inr REAL DEFAULT 0,
                    reason TEXT NOT NULL,
                    requested_by_employee_id TEXT REFERENCES employees(id),
                    status TEXT NOT NULL DEFAULT 'pending_approval',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS approval_requests (
                    id TEXT PRIMARY KEY,
                    request_type TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    payload TEXT NOT NULL DEFAULT '{}',
                    requested_by_employee_id TEXT REFERENCES employees(id),
                    decided_by_employee_id TEXT REFERENCES employees(id),
                    status TEXT NOT NULL DEFAULT 'pending',
                    decision_notes TEXT,
                    created_at TEXT NOT NULL,
                    decided_at TEXT
                );

                CREATE TABLE IF NOT EXISTS notifications (
                    id TEXT PRIMARY KEY,
                    employee_id TEXT REFERENCES employees(id),
                    target_role TEXT,
                    title TEXT NOT NULL,
                    message TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'info',
                    category TEXT NOT NULL DEFAULT 'system',
                    is_read INTEGER NOT NULL DEFAULT 0,
                    link_path TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS activity_logs (
                    id TEXT PRIMARY KEY,
                    actor_employee_id TEXT REFERENCES employees(id),
                    actor_name TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT,
                    description TEXT NOT NULL,
                    metadata TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS company_knowledge (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tags TEXT NOT NULL DEFAULT '[]',
                    is_published INTEGER NOT NULL DEFAULT 1,
                    updated_by_name TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    employee_id TEXT REFERENCES employees(id),
                    title TEXT NOT NULL DEFAULT 'Voice Session',
                    language TEXT NOT NULL DEFAULT 'auto',
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS conversation_messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    language TEXT,
                    intent TEXT,
                    tool_calls TEXT DEFAULT '[]',
                    metadata TEXT DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                """
            )
            count = conn.execute("SELECT COUNT(*) FROM departments").fetchone()[0]
            if count == 0:
                self._seed(conn)

    def _seed(self, conn: sqlite3.Connection) -> None:
        now = datetime.now(timezone.utc)
        iso = lambda dt: dt.isoformat()
        ts = iso(now)

        departments = [
            ("10000000-0000-0000-0000-000000000001", "Engineering", "ENG", "Product development, backend, frontend, and platform engineering", "Vikram Reddy", "eng@officeops.internal", 12, ts, ts),
            ("10000000-0000-0000-0000-000000000002", "IT Operations", "IT", "Hardware support, networks, endpoint security, and device monitoring", "Ravi Kumar", "it@officeops.internal", 4, ts, ts),
            ("10000000-0000-0000-0000-000000000003", "Human Resources", "HR", "People operations, onboarding, policies, and employee experience", "Priya Sharma", "hr@officeops.internal", 24, ts, ts),
            ("10000000-0000-0000-0000-000000000004", "Administration", "ADM", "Assets, inventory, procurement, and facilities", "Anil Rao", "admin@officeops.internal", 24, ts, ts),
            ("10000000-0000-0000-0000-000000000005", "Design", "DES", "UI/UX design, brand systems, and user research", "Meera Nair", "design@officeops.internal", 24, ts, ts),
        ]
        conn.executemany("INSERT INTO departments VALUES (?,?,?,?,?,?,?,?,?)", departments)

        profiles = [
            ("20000000-0000-0000-0000-000000000001", None, "saketh@officeops.ai", "Saketh Reddy", "employee", "auto", "SR", 1, ts, ts),
            ("20000000-0000-0000-0000-000000000002", None, "ravi.it@officeops.ai", "Ravi Kumar", "technician", "te-IN", "RK", 1, ts, ts),
            ("20000000-0000-0000-0000-000000000003", None, "priya.hr@officeops.ai", "Priya Sharma", "hr", "en-IN", "PS", 1, ts, ts),
            ("20000000-0000-0000-0000-000000000004", None, "admin@officeops.ai", "Anil Rao", "admin", "en-IN", "AR", 1, ts, ts),
            ("20000000-0000-0000-0000-000000000005", None, "kiran.it@officeops.ai", "Kiran Babu", "technician", "tenglish", "KB", 1, ts, ts),
            ("20000000-0000-0000-0000-000000000006", None, "ananya@officeops.ai", "Ananya Verma", "employee", "en-IN", "AV", 1, ts, ts),
        ]
        conn.executemany("INSERT INTO profiles VALUES (?,?,?,?,?,?,?,?,?,?)", profiles)

        employees = [
            ("30000000-0000-0000-0000-000000000001", "EMP-101", "20000000-0000-0000-0000-000000000001", "Saketh Reddy", "saketh@officeops.ai", "10000000-0000-0000-0000-000000000001", "Senior Software Engineer", "2024-03-15", None, "+91-9876543201", "Hyderabad HQ - Floor 4", "active", ts, ts),
            ("30000000-0000-0000-0000-000000000002", "EMP-102", "20000000-0000-0000-0000-000000000002", "Ravi Kumar", "ravi.it@officeops.ai", "10000000-0000-0000-0000-000000000002", "Lead IT Support Engineer", "2023-06-01", None, "+91-9876543202", "Hyderabad HQ - Floor 2", "active", ts, ts),
            ("30000000-0000-0000-0000-000000000003", "EMP-103", "20000000-0000-0000-0000-000000000003", "Priya Sharma", "priya.hr@officeops.ai", "10000000-0000-0000-0000-000000000003", "HR Operations Manager", "2022-11-10", None, "+91-9876543203", "Hyderabad HQ - Floor 3", "active", ts, ts),
            ("30000000-0000-0000-0000-000000000004", "EMP-104", "20000000-0000-0000-0000-000000000004", "Anil Rao", "admin@officeops.ai", "10000000-0000-0000-0000-000000000004", "VP Operations & IT Admin", "2021-08-20", None, "+91-9876543204", "Hyderabad HQ - Floor 5", "active", ts, ts),
            ("30000000-0000-0000-0000-000000000005", "EMP-105", "20000000-0000-0000-0000-000000000005", "Kiran Babu", "kiran.it@officeops.ai", "10000000-0000-0000-0000-000000000002", "Systems & Network Specialist", "2024-01-08", None, "+91-9876543205", "Hyderabad HQ - Floor 2", "active", ts, ts),
            ("30000000-0000-0000-0000-000000000006", "EMP-106", "20000000-0000-0000-0000-000000000006", "Ananya Verma", "ananya@officeops.ai", "10000000-0000-0000-0000-000000000005", "Product Designer", "2024-07-01", None, "+91-9876543206", "Hyderabad HQ - Floor 4", "active", ts, ts),
            ("30000000-0000-0000-0000-000000000007", "EMP-107", None, "Vikram Reddy", "vikram@officeops.ai", "10000000-0000-0000-0000-000000000001", "Engineering Director", "2021-05-03", None, "+91-9876543207", "Hyderabad HQ - Floor 5", "active", ts, ts),
            ("30000000-0000-0000-0000-000000000008", "EMP-108", None, "Deepika Joshi", "deepika@officeops.ai", "10000000-0000-0000-0000-000000000001", "Frontend Developer", "2025-02-10", None, "+91-9876543208", "Hyderabad HQ - Floor 4", "active", ts, ts),
        ]
        conn.executemany("INSERT INTO employees VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", employees)

        technicians = [
            ("40000000-0000-0000-0000-000000000001", "30000000-0000-0000-0000-000000000002", json.dumps(["laptop_boot", "slow_performance", "hardware_replacement", "software_install", "app_crash", "monitor", "peripherals"]), "Hardware & Performance", 1, 6, 1, ts, ts),
            ("40000000-0000-0000-0000-000000000002", "30000000-0000-0000-0000-000000000005", json.dumps(["network", "software_install", "app_crash", "other", "peripherals"]), "Networking & Software", 1, 6, 1, ts, ts),
        ]
        conn.executemany("INSERT INTO technicians VALUES (?,?,?,?,?,?,?,?,?)", technicians)

        assets = [
            ("50000000-0000-0000-0000-000000000001", "LAP-101", "MacBook Pro 14 (M3)", "laptop", "Apple", "MacBook Pro 14", "C02YM001OPS", "assigned", "30000000-0000-0000-0000-000000000001", "2024-03-10", "2027-03-10", "M3 Pro, 16GB RAM, 512GB SSD", "Primary dev laptop for Saketh Reddy", ts, ts),
            ("50000000-0000-0000-0000-000000000002", "LAP-102", "Dell Latitude 5540", "laptop", "Dell", "Latitude 5540", "DL5540OPS02", "assigned", "30000000-0000-0000-0000-000000000006", "2024-06-20", "2027-06-20", "i7-1365U, 16GB RAM, 512GB SSD", "Design team workstation", ts, ts),
            ("50000000-0000-0000-0000-000000000003", "LAP-103", "ThinkPad X1 Carbon Gen 11", "laptop", "Lenovo", "X1 Carbon G11", "LNX1COPS03", "assigned", "30000000-0000-0000-0000-000000000008", "2025-01-15", "2028-01-15", "i7, 16GB RAM, 1TB SSD", "Frontend dev machine", ts, ts),
            ("50000000-0000-0000-0000-000000000004", "LAP-201", "ThinkPad T14 Gen 4", "laptop", "Lenovo", "T14 Gen 4", "LNT14OPS201", "available", None, "2026-08-01", "2029-08-01", "i7, 16GB RAM, 512GB SSD", "Ready for onboarding allocation", ts, ts),
            ("50000000-0000-0000-0000-000000000005", "LAP-202", "ThinkPad T14 Gen 4", "laptop", "Lenovo", "T14 Gen 4", "LNT14OPS202", "available", None, "2026-08-01", "2029-08-01", "i7, 16GB RAM, 512GB SSD", "Ready for onboarding allocation", ts, ts),
            ("50000000-0000-0000-0000-000000000006", "LAP-203", "Dell Latitude 5540", "laptop", "Dell", "Latitude 5540", "DL5540OPS203", "available", None, "2026-09-12", "2029-09-12", "i7, 16GB RAM, 512GB SSD", "Ready for onboarding allocation", ts, ts),
            ("50000000-0000-0000-0000-000000000007", "LAP-204", "Dell Latitude 5540", "laptop", "Dell", "Latitude 5540", "DL5540OPS204", "available", None, "2026-09-12", "2029-09-12", "i7, 16GB RAM, 512GB SSD", "Ready for onboarding allocation", ts, ts),
            ("50000000-0000-0000-0000-000000000008", "MON-101", "Dell UltraSharp 27\" 4K", "monitor", "Dell", "U2723QE", "DLM27OPS101", "available", None, "2026-04-01", "2029-04-01", "27-inch IPS 4K USB-C Hub", "Available in IT store", ts, ts),
            ("50000000-0000-0000-0000-000000000009", "MON-102", "Dell UltraSharp 27\" 4K", "monitor", "Dell", "U2723QE", "DLM27OPS102", "available", None, "2026-04-01", "2029-04-01", "27-inch IPS 4K USB-C Hub", "Available in IT store", ts, ts),
            ("50000000-0000-0000-0000-000000000010", "MON-103", "LG 27\" QHD Ergo", "monitor", "LG", "27QN880", "LGM27OPS103", "assigned", "30000000-0000-0000-0000-000000000006", "2025-03-01", "2028-03-01", "27-inch QHD USB-C", "Assigned to Ananya Verma", ts, ts),
            ("50000000-0000-0000-0000-000000000011", "HST-101", "Jabra Evolve2 65", "headset", "Jabra", "Evolve2 65", "JBR65OPS101", "available", None, "2026-02-10", "2028-02-10", "Wireless ANC headset", "Available", ts, ts),
            ("50000000-0000-0000-0000-000000000012", "KBD-101", "Keychron K2 Pro", "keyboard", "Keychron", "K2 Pro", "KCK2OPS101", "under_maintenance", None, "2024-09-01", "2026-09-01", "Mechanical Wireless", "Keycap switch replacement", ts, ts),
        ]
        conn.executemany("INSERT INTO assets VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", assets)

        inventory = [
            ("60000000-0000-0000-0000-000000000001", "INV-LAP-01", "Developer Laptops (16GB/512GB)", "laptop", 4, 3, "units", 95000.0, "IT Store - Rack A", ts, ts),
            ("60000000-0000-0000-0000-000000000002", "INV-MON-01", "27-inch 4K USB-C Monitors", "monitor", 2, 3, "units", 32000.0, "IT Store - Rack B", ts, ts),
            ("60000000-0000-0000-0000-000000000003", "INV-KBD-01", "Wireless Keyboards", "keyboard", 9, 4, "units", 3500.0, "IT Store - Cabinet C", ts, ts),
            ("60000000-0000-0000-0000-000000000004", "INV-MOU-01", "Ergonomic Wireless Mouse", "mouse", 12, 5, "units", 2200.0, "IT Store - Cabinet C", ts, ts),
            ("60000000-0000-0000-0000-000000000005", "INV-ETH-01", "Cat6 Ethernet Cables (3m)", "ethernet_cable", 18, 10, "cables", 450.0, "IT Store - Bin 4", ts, ts),
            ("60000000-0000-0000-0000-000000000006", "INV-CHG-01", "USB-C 100W Laptop Chargers", "charger", 1, 3, "units", 4200.0, "IT Store - Cabinet D", ts, ts),
            ("60000000-0000-0000-0000-000000000007", "INV-HST-01", "Noise-Cancelling Headsets", "headset", 3, 2, "units", 11500.0, "IT Store - Rack B", ts, ts),
        ]
        conn.executemany("INSERT INTO inventory VALUES (?,?,?,?,?,?,?,?,?,?,?)", inventory)

        devices = [
            ("70000000-0000-0000-0000-000000000001", "DEV-SAKETH-LAP101", "saketh-mbp14", "50000000-0000-0000-0000-000000000001", "30000000-0000-0000-0000-000000000001", "macOS / Dev Seed", 68.4, 92.1, 74.5, 1.3, 1, "critical", iso(now - timedelta(seconds=15)), 0, ts, ts),
            ("70000000-0000-0000-0000-000000000002", "DEV-ANANYA-LAP102", "ananya-lat5540", "50000000-0000-0000-0000-000000000002", "30000000-0000-0000-0000-000000000006", "Windows 11 Pro", 34.2, 58.6, 51.0, 6.6, 1, "healthy", iso(now - timedelta(seconds=12)), 0, ts, ts),
            ("70000000-0000-0000-0000-000000000003", "DEV-DEEPIKA-LAP103", "deepika-x1c", "50000000-0000-0000-0000-000000000003", "30000000-0000-0000-0000-000000000008", "Ubuntu 24.04 LTS", 41.0, 79.3, 62.4, 3.3, 1, "warning", iso(now - timedelta(seconds=10)), 0, ts, ts),
            ("70000000-0000-0000-0000-000000000004", "DEV-KIOSK-IT01", "it-bench-01", None, "30000000-0000-0000-0000-000000000002", "Windows 11 Pro", 0.0, 0.0, 0.0, 0.0, 0, "offline", iso(now - timedelta(minutes=42)), 0, ts, ts),
        ]
        conn.executemany("INSERT INTO devices VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", devices)

        tickets = [
            ("80000000-0000-0000-0000-000000000001", "TKT-1001", "30000000-0000-0000-0000-000000000001", "10000000-0000-0000-0000-000000000001", "Laptop running slow during Docker builds", "System slows down noticeably with multiple IDE windows and Docker containers.", "slow_performance", "medium", "40000000-0000-0000-0000-000000000001", "70000000-0000-0000-0000-000000000001", "resolved", "Cleared Docker build cache and restarted background indexing service. Recommended RAM upgrade if issue recurs.", "web", None, iso(now - timedelta(days=5)), iso(now - timedelta(days=7)), iso(now - timedelta(days=5))),
            ("80000000-0000-0000-0000-000000000002", "TKT-1002", "30000000-0000-0000-0000-000000000006", "10000000-0000-0000-0000-000000000005", "Figma desktop app crashing on export", "App exits unexpectedly when exporting large 4K frames.", "app_crash", "high", "40000000-0000-0000-0000-000000000002", "70000000-0000-0000-0000-000000000002", "in_progress", None, "voice_agent", None, None, iso(now - timedelta(days=1)), iso(now - timedelta(hours=12))),
            ("80000000-0000-0000-0000-000000000003", "TKT-1003", "30000000-0000-0000-0000-000000000008", "10000000-0000-0000-0000-000000000001", "VPN disconnects intermittently on Floor 4", "Office VPN drops every 20-30 minutes during calls.", "network", "high", "40000000-0000-0000-0000-000000000002", "70000000-0000-0000-0000-000000000003", "assigned", None, "web", None, None, iso(now - timedelta(hours=6)), iso(now - timedelta(hours=4))),
        ]
        conn.executemany("INSERT INTO tickets VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", tickets)

        knowledge = [
            (new_uuid(), "Laptop Request & Replacement Policy", "asset_policy", "Full-time employees are eligible for one primary laptop refreshed every 36 months. If a laptop shows recurring performance issues (2 or more tickets within 30 days) or critical RAM/disk utilization over 90%, IT may recommend a RAM upgrade or hardware replacement. Replacement laptops above INR 80,000 require Operations Admin approval.", json.dumps(["laptop", "replacement", "policy", "upgrade"]), 1, "Anil Rao", ts, ts),
            (new_uuid(), "Extra Monitor Allocation Policy", "asset_policy", "Engineering, Design, and Analytics employees may request one secondary 27-inch monitor via OfficeOps Voice Assistant. Inventory is checked live before creating an allocation request. If stock is available, IT Operations approves and fulfills within 1 business day; otherwise a purchase request is queued.", json.dumps(["monitor", "allocation", "display"]), 1, "Anil Rao", ts, ts),
            (new_uuid(), "IT Support SLA & Priority Guidelines", "it_policy", "Critical priority (complete work stoppage, laptop won't boot, RAM >90% recurring): 2-hour response. High priority (network outages, app crashes): 4-hour response. Medium priority (slow performance, monitor issues): 12-hour response. Low priority (accessories, general queries): 24-hour response.", json.dumps(["sla", "priority", "tickets", "support"]), 1, "Ravi Kumar", ts, ts),
            (new_uuid(), "Developer Onboarding Checklist Standard", "onboarding", "Every joining software developer requires: (1) Employee account request, (2) Laptop allocation (16GB RAM minimum), (3) Email access request, (4) GitHub, Jira, Slack & VPN software access requests, (5) ID card request, (6) Department introduction, (7) Orientation session, and (8) Asset acknowledgement. External accounts are tracked as provisioning requests pending IT execution.", json.dumps(["onboarding", "developer", "checklist", "hr"]), 1, "Priya Sharma", ts, ts),
            (new_uuid(), "Slow Laptop Troubleshooting Steps", "troubleshooting", "Before replacing hardware: 1) Check live CPU/RAM/Disk heartbeat telemetry. 2) Verify if previous performance tickets exist in the last 30 days. 3) Close high-memory browser tabs and Docker containers. 4) Restart the device and check pending OS updates. 5) Escalate to Hardware & Performance technician if RAM stays above 85%.", json.dumps(["slow", "laptop", "ram", "troubleshooting"]), 1, "Ravi Kumar", ts, ts),
            (new_uuid(), "Procurement & Approval Rules", "approval_rules", "Purchase requests require explicit user confirmation and Admin approval before ordering. Low-stock alerts trigger automatically whenever item quantity is at or below minimum stock level. Single-item accessory allocations under INR 5,000 can be approved by IT leads; laptop purchases always require VP Operations approval.", json.dumps(["approval", "purchase", "procurement", "low-stock"]), 1, "Anil Rao", ts, ts),
            (new_uuid(), "Software Access Request Procedure", "software_access", "Employees and HR can request access to GitHub, Jira, Figma, Slack, AWS, and VPN through OfficeOps. Requests are logged with justification and routed to IT Security. Provisioning is represented as a tracked request and fulfilled after manager approval.", json.dumps(["software", "access", "github", "jira", "vpn"]), 1, "Ravi Kumar", ts, ts),
        ]
        conn.executemany("INSERT INTO company_knowledge VALUES (?,?,?,?,?,?,?,?,?)", knowledge)

        notifications = [
            (new_uuid(), "30000000-0000-0000-0000-000000000001", "employee", "High RAM usage detected", "Your assigned laptop (LAP-101) last reported 92.1% RAM utilization.", "critical", "device", 0, "/devices", iso(now - timedelta(minutes=2))),
            (new_uuid(), "30000000-0000-0000-0000-000000000004", "admin", "Low stock: USB-C 100W Chargers", "Only 1 unit remaining (minimum stock level: 3).", "warning", "inventory", 0, "/inventory", iso(now - timedelta(minutes=18))),
            (new_uuid(), "30000000-0000-0000-0000-000000000004", "admin", "Low stock: 27-inch 4K Monitors", "2 units remaining (minimum stock level: 3).", "warning", "inventory", 0, "/inventory", iso(now - timedelta(minutes=25))),
            (new_uuid(), "30000000-0000-0000-0000-000000000002", "technician", "Device offline: it-bench-01", "Last heartbeat exceeded configured offline threshold.", "warning", "device", 0, "/devices", iso(now - timedelta(minutes=42))),
        ]
        conn.executemany("INSERT INTO notifications VALUES (?,?,?,?,?,?,?,?,?,?)", notifications)

        logs = [
            (new_uuid(), None, "System Monitor", "device_alert", "device", "DEV-SAKETH-LAP101", "High RAM alert (92.1%) recorded on saketh-mbp14 (LAP-101).", "{}", iso(now - timedelta(minutes=2))),
            (new_uuid(), "30000000-0000-0000-0000-000000000002", "Ravi Kumar", "ticket_resolved", "ticket", "TKT-1001", "Resolved prior slow performance ticket for Saketh Reddy.", "{}", iso(now - timedelta(days=5))),
            (new_uuid(), None, "System Monitor", "device_offline", "device", "DEV-KIOSK-IT01", "it-bench-01 marked offline after missing heartbeats.", "{}", iso(now - timedelta(minutes=42))),
            (new_uuid(), "30000000-0000-0000-0000-000000000006", "OfficeOps AI", "ticket_created", "ticket", "TKT-1002", "Created high-priority crash ticket for Ananya Verma via Voice Agent.", "{}", iso(now - timedelta(days=1))),
        ]
        conn.executemany("INSERT INTO activity_logs VALUES (?,?,?,?,?,?,?,?,?)", logs)

    # Generic helpers
    def _row_to_dict(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        d = dict(row)
        for key in ("skills", "tags", "metadata", "payload", "tool_calls"):
            if key in d and isinstance(d[key], str):
                try:
                    d[key] = json.loads(d[key])
                except (json.JSONDecodeError, TypeError):
                    pass
        for key in ("is_active", "is_available", "network_connected", "is_real_agent", "is_internal", "laptop_allocated", "is_read", "is_published"):
            if key in d and d[key] in (0, 1):
                d[key] = bool(d[key])
        return d

    def fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with _LOCK, self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_dict(r) for r in rows if r is not None]

    def fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with _LOCK, self._connect() as conn:
            row = conn.execute(sql, params).fetchone()
            return self._row_to_dict(row)

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        with _LOCK, self._connect() as conn:
            cur = conn.execute(sql, params)
            conn.commit()
            return cur.rowcount

    def insert(self, table: str, data: dict[str, Any]) -> dict[str, Any]:
        record = dict(data)
        now = utcnow_iso()
        if "id" not in record:
            record["id"] = new_uuid()
        cols_in_table = self._table_columns(table)
        for ts_col in ("created_at", "updated_at", "requested_at", "allocated_at", "recorded_at"):
            if ts_col in cols_in_table and ts_col not in record:
                record[ts_col] = now

        filtered = {k: self._serialize(v) for k, v in record.items() if k in cols_in_table}
        keys = ", ".join(filtered.keys())
        placeholders = ", ".join("?" for _ in filtered)
        with _LOCK, self._connect() as conn:
            conn.execute(f"INSERT INTO {table} ({keys}) VALUES ({placeholders})", tuple(filtered.values()))
            conn.commit()
            row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (filtered["id"],)).fetchone()
            return self._row_to_dict(row) or record

    def update(self, table: str, row_id: str, data: dict[str, Any]) -> dict[str, Any] | None:
        cols_in_table = self._table_columns(table)
        filtered = {k: self._serialize(v) for k, v in data.items() if k in cols_in_table and k != "id"}
        if "updated_at" in cols_in_table and "updated_at" not in filtered:
            filtered["updated_at"] = utcnow_iso()
        if not filtered:
            return self.fetch_one(f"SELECT * FROM {table} WHERE id = ?", (row_id,))
        assignments = ", ".join(f"{k} = ?" for k in filtered.keys())
        with _LOCK, self._connect() as conn:
            conn.execute(f"UPDATE {table} SET {assignments} WHERE id = ?", (*filtered.values(), row_id))
            conn.commit()
            row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
            return self._row_to_dict(row)

    def _table_columns(self, table: str) -> set[str]:
        with _LOCK, self._connect() as conn:
            rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
            return {r["name"] for r in rows}

    @staticmethod
    def _serialize(value: Any) -> Any:
        if isinstance(value, (dict, list)):
            return json.dumps(value)
        if isinstance(value, bool):
            return 1 if value else 0
        return value

    def allocate_asset_tx(self, asset_id: str, employee_id: str, allocated_by: str | None, notes: str = "") -> dict[str, Any]:
        """Atomic SQLite transaction mirroring allocate_asset_atomic() in schema.sql."""
        with _LOCK, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                asset = conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
                if not asset:
                    conn.rollback()
                    return {"ok": False, "error": "Asset not found."}
                if asset["status"] != "available":
                    conn.rollback()
                    return {"ok": False, "error": f"Asset {asset['asset_tag']} is currently {asset['status']}."}

                now = utcnow_iso()
                conn.execute(
                    "UPDATE assets SET status = 'assigned', assigned_employee_id = ?, updated_at = ? WHERE id = ?",
                    (employee_id, now, asset_id),
                )
                alloc_id = new_uuid()
                conn.execute(
                    """INSERT INTO asset_allocations (id, asset_id, employee_id, allocated_by_employee_id, allocated_at, status, notes, created_at)
                       VALUES (?, ?, ?, ?, ?, 'allocated', ?, ?)""",
                    (alloc_id, asset_id, employee_id, allocated_by, now, notes, now),
                )
                # Keep inventory table roughly synced if matching category exists
                conn.execute(
                    "UPDATE inventory SET quantity = MAX(0, quantity - 1), updated_at = ? WHERE category = ?",
                    (now, asset["category"]),
                )
                conn.commit()
                return {
                    "ok": True,
                    "allocation_id": alloc_id,
                    "asset_id": asset_id,
                    "asset_tag": asset["asset_tag"],
                    "asset_name": asset["name"],
                    "category": asset["category"],
                }
            except Exception as exc:
                conn.rollback()
                return {"ok": False, "error": str(exc)}

    def reset_demo_data(self) -> None:
        """Drop and re-seed all local SQLite dev tables cleanly for fresh demo rounds."""
        with _LOCK, self._connect() as conn:
            conn.execute("PRAGMA foreign_keys = OFF;")
            tables = [
                r["name"]
                for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                if not r["name"].startswith("sqlite_")
            ]
            for tbl in tables:
                conn.execute(f"DROP TABLE IF EXISTS {tbl};")
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.commit()
        self._init_db()

    def next_sequence_code(self, table: str, column: str, prefix: str, start: int = 1001) -> str:
        rows = self.fetch_all(f"SELECT {column} FROM {table}")
        max_num = start - 1
        for r in rows:
            val = str(r.get(column) or "")
            if val.startswith(prefix):
                suffix = val[len(prefix):]
                if suffix.isdigit():
                    max_num = max(max_num, int(suffix))
        return f"{prefix}{max_num + 1}"
