-- OfficeOps AI - Complete PostgreSQL Schema for Supabase
-- Run this in Supabase SQL Editor first, then policies.sql, then seed.sql

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Helper trigger for updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 1. departments
CREATE TABLE IF NOT EXISTS departments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL UNIQUE,
    code TEXT NOT NULL UNIQUE,
    description TEXT,
    head_name TEXT,
    email TEXT,
    sla_hours INT NOT NULL DEFAULT 24,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. profiles (linked to auth.users when using Supabase Auth)
CREATE TABLE IF NOT EXISTS profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    auth_user_id UUID UNIQUE,
    email TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('employee', 'technician', 'hr', 'admin')) DEFAULT 'employee',
    preferred_language TEXT NOT NULL CHECK (preferred_language IN ('en-IN', 'te-IN', 'tenglish', 'auto')) DEFAULT 'auto',
    avatar_initials TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. employees
CREATE TABLE IF NOT EXISTS employees (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_code TEXT NOT NULL UNIQUE,
    profile_id UUID REFERENCES profiles(id) ON DELETE SET NULL,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    department_id UUID REFERENCES departments(id) ON DELETE SET NULL,
    designation TEXT NOT NULL,
    joining_date DATE NOT NULL DEFAULT CURRENT_DATE,
    manager_id UUID REFERENCES employees(id) ON DELETE SET NULL,
    phone TEXT,
    location TEXT DEFAULT 'Hyderabad HQ',
    status TEXT NOT NULL CHECK (status IN ('active', 'onboarding', 'on_leave', 'offboarded')) DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. technicians
CREATE TABLE IF NOT EXISTS technicians (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id UUID NOT NULL UNIQUE REFERENCES employees(id) ON DELETE CASCADE,
    skills TEXT[] NOT NULL DEFAULT ARRAY['general'],
    specialization TEXT NOT NULL DEFAULT 'General IT',
    is_available BOOLEAN NOT NULL DEFAULT TRUE,
    max_active_tickets INT NOT NULL DEFAULT 6,
    current_workload INT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. assets
CREATE TABLE IF NOT EXISTS assets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    asset_tag TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('laptop', 'desktop', 'monitor', 'keyboard', 'mouse', 'ethernet_cable', 'charger', 'headset', 'accessory')),
    brand TEXT,
    model TEXT,
    serial_number TEXT UNIQUE,
    status TEXT NOT NULL CHECK (status IN ('available', 'assigned', 'under_maintenance', 'damaged', 'retired')) DEFAULT 'available',
    assigned_employee_id UUID REFERENCES employees(id) ON DELETE SET NULL,
    purchase_date DATE,
    warranty_expiry DATE,
    specs TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. inventory
CREATE TABLE IF NOT EXISTS inventory (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sku TEXT NOT NULL UNIQUE,
    item_name TEXT NOT NULL,
    category TEXT NOT NULL,
    quantity INT NOT NULL CHECK (quantity >= 0) DEFAULT 0,
    min_stock_level INT NOT NULL CHECK (min_stock_level >= 0) DEFAULT 2,
    unit TEXT NOT NULL DEFAULT 'units',
    unit_cost_inr NUMERIC(12, 2) DEFAULT 0,
    location TEXT DEFAULT 'Central IT Store',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. devices (monitored machines)
CREATE TABLE IF NOT EXISTS devices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_identifier TEXT NOT NULL UNIQUE,
    hostname TEXT NOT NULL,
    asset_id UUID REFERENCES assets(id) ON DELETE SET NULL,
    assigned_employee_id UUID REFERENCES employees(id) ON DELETE SET NULL,
    os_info TEXT,
    cpu_percent NUMERIC(5, 2) DEFAULT 0,
    ram_percent NUMERIC(5, 2) DEFAULT 0,
    disk_percent NUMERIC(5, 2) DEFAULT 0,
    available_memory_gb NUMERIC(8, 2) DEFAULT 0,
    network_connected BOOLEAN NOT NULL DEFAULT TRUE,
    health_status TEXT NOT NULL CHECK (health_status IN ('healthy', 'warning', 'critical', 'offline')) DEFAULT 'offline',
    last_heartbeat TIMESTAMPTZ,
    is_real_agent BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. device_heartbeats
CREATE TABLE IF NOT EXISTS device_heartbeats (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id UUID NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    cpu_percent NUMERIC(5, 2) NOT NULL,
    ram_percent NUMERIC(5, 2) NOT NULL,
    disk_percent NUMERIC(5, 2) NOT NULL,
    available_memory_gb NUMERIC(8, 2),
    network_connected BOOLEAN NOT NULL DEFAULT TRUE,
    health_status TEXT NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 9. tickets
CREATE TABLE IF NOT EXISTS tickets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_number TEXT NOT NULL UNIQUE,
    employee_id UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    department_id UUID REFERENCES departments(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('laptop_boot', 'slow_performance', 'network', 'peripherals', 'monitor', 'software_install', 'app_crash', 'hardware_replacement', 'other')),
    priority TEXT NOT NULL CHECK (priority IN ('low', 'medium', 'high', 'critical')) DEFAULT 'medium',
    assigned_technician_id UUID REFERENCES technicians(id) ON DELETE SET NULL,
    device_id UUID REFERENCES devices(id) ON DELETE SET NULL,
    status TEXT NOT NULL CHECK (status IN ('open', 'assigned', 'in_progress', 'waiting_for_employee', 'resolved', 'closed')) DEFAULT 'open',
    resolution_notes TEXT,
    source TEXT NOT NULL DEFAULT 'voice_agent',
    idempotency_key TEXT UNIQUE,
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 10. ticket_comments
CREATE TABLE IF NOT EXISTS ticket_comments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id UUID NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    author_employee_id UUID REFERENCES employees(id) ON DELETE SET NULL,
    author_name TEXT NOT NULL,
    body TEXT NOT NULL,
    is_internal BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 11. asset_allocations
CREATE TABLE IF NOT EXISTS asset_allocations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    asset_id UUID NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    employee_id UUID NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    allocated_by_employee_id UUID REFERENCES employees(id) ON DELETE SET NULL,
    allocated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    returned_at TIMESTAMPTZ,
    status TEXT NOT NULL CHECK (status IN ('requested', 'approved', 'allocated', 'returned', 'rejected')) DEFAULT 'requested',
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 12. onboarding
CREATE TABLE IF NOT EXISTS onboarding (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    onboarding_code TEXT NOT NULL UNIQUE,
    employee_id UUID REFERENCES employees(id) ON DELETE SET NULL,
    candidate_name TEXT NOT NULL,
    candidate_email TEXT,
    department_id UUID REFERENCES departments(id) ON DELETE SET NULL,
    designation TEXT NOT NULL DEFAULT 'Software Developer',
    joining_date DATE NOT NULL,
    created_by_employee_id UUID REFERENCES employees(id) ON DELETE SET NULL,
    status TEXT NOT NULL CHECK (status IN ('planned', 'in_progress', 'blocked_inventory', 'completed')) DEFAULT 'planned',
    progress_percent INT NOT NULL DEFAULT 0 CHECK (progress_percent >= 0 AND progress_percent <= 100),
    laptop_allocated BOOLEAN NOT NULL DEFAULT FALSE,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 13. onboarding_tasks
CREATE TABLE IF NOT EXISTS onboarding_tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    onboarding_id UUID NOT NULL REFERENCES onboarding(id) ON DELETE CASCADE,
    task_type TEXT NOT NULL,
    title TEXT NOT NULL,
    owner_department TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'in_progress', 'completed', 'blocked')) DEFAULT 'pending',
    due_date DATE,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 14. software_access_requests
CREATE TABLE IF NOT EXISTS software_access_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id UUID REFERENCES employees(id) ON DELETE SET NULL,
    onboarding_id UUID REFERENCES onboarding(id) ON DELETE SET NULL,
    software_name TEXT NOT NULL,
    access_level TEXT NOT NULL DEFAULT 'standard',
    justification TEXT,
    status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'provisioned', 'rejected')) DEFAULT 'pending',
    requested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 15. purchase_requests
CREATE TABLE IF NOT EXISTS purchase_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    pr_number TEXT NOT NULL UNIQUE,
    inventory_item_id UUID REFERENCES inventory(id) ON DELETE SET NULL,
    item_name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'laptop',
    quantity INT NOT NULL CHECK (quantity > 0),
    estimated_cost_inr NUMERIC(12, 2) DEFAULT 0,
    reason TEXT NOT NULL,
    requested_by_employee_id UUID REFERENCES employees(id) ON DELETE SET NULL,
    status TEXT NOT NULL CHECK (status IN ('draft', 'pending_approval', 'approved', 'ordered', 'received', 'rejected')) DEFAULT 'pending_approval',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 16. approval_requests
CREATE TABLE IF NOT EXISTS approval_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_type TEXT NOT NULL CHECK (request_type IN ('asset_allocation', 'purchase_request', 'software_access', 'onboarding_batch', 'inventory_update')),
    entity_type TEXT NOT NULL,
    entity_id UUID,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    requested_by_employee_id UUID REFERENCES employees(id) ON DELETE SET NULL,
    decided_by_employee_id UUID REFERENCES employees(id) ON DELETE SET NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'rejected')) DEFAULT 'pending',
    decision_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at TIMESTAMPTZ
);

-- 17. notifications
CREATE TABLE IF NOT EXISTS notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id UUID REFERENCES employees(id) ON DELETE CASCADE,
    target_role TEXT,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('info', 'success', 'warning', 'critical')) DEFAULT 'info',
    category TEXT NOT NULL DEFAULT 'system',
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    link_path TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 18. activity_logs
CREATE TABLE IF NOT EXISTS activity_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_employee_id UUID REFERENCES employees(id) ON DELETE SET NULL,
    actor_name TEXT NOT NULL,
    action_type TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT,
    description TEXT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 19. company_knowledge
CREATE TABLE IF NOT EXISTS company_knowledge (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('it_policy', 'troubleshooting', 'asset_policy', 'software_access', 'hr_policy', 'onboarding', 'department', 'faq', 'approval_rules')),
    content TEXT NOT NULL,
    tags TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    is_published BOOLEAN NOT NULL DEFAULT TRUE,
    updated_by_name TEXT,
    search_vector TSVECTOR GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(title, '') || ' ' || coalesce(category, '') || ' ' || coalesce(content, ''))
    ) STORED,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 20. conversations
CREATE TABLE IF NOT EXISTS conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id UUID REFERENCES employees(id) ON DELETE CASCADE,
    title TEXT NOT NULL DEFAULT 'Voice Session',
    language TEXT NOT NULL DEFAULT 'auto',
    status TEXT NOT NULL CHECK (status IN ('active', 'ended')) DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 21. conversation_messages
CREATE TABLE IF NOT EXISTS conversation_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'tool', 'system')),
    content TEXT NOT NULL,
    language TEXT,
    intent TEXT,
    tool_calls JSONB DEFAULT '[]'::jsonb,
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_employees_department ON employees(department_id);
CREATE INDEX IF NOT EXISTS idx_employees_email ON employees(email);
CREATE INDEX IF NOT EXISTS idx_assets_status_category ON assets(status, category);
CREATE INDEX IF NOT EXISTS idx_assets_employee ON assets(assigned_employee_id);
CREATE INDEX IF NOT EXISTS idx_tickets_employee ON tickets(employee_id);
CREATE INDEX IF NOT EXISTS idx_tickets_status_priority ON tickets(status, priority);
CREATE INDEX IF NOT EXISTS idx_tickets_technician ON tickets(assigned_technician_id);
CREATE INDEX IF NOT EXISTS idx_devices_employee ON devices(assigned_employee_id);
CREATE INDEX IF NOT EXISTS idx_devices_status ON devices(health_status);
CREATE INDEX IF NOT EXISTS idx_heartbeats_device_time ON device_heartbeats(device_id, recorded_at DESC);
CREATE INDEX IF NOT EXISTS idx_onboarding_status ON onboarding(status);
CREATE INDEX IF NOT EXISTS idx_notifications_employee ON notifications(employee_id, is_read);
CREATE INDEX IF NOT EXISTS idx_activity_logs_created ON activity_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_knowledge_search ON company_knowledge USING GIN(search_vector);
CREATE INDEX IF NOT EXISTS idx_conversation_messages_conv ON conversation_messages(conversation_id, created_at);

-- Updated_at triggers
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'departments', 'profiles', 'employees', 'technicians', 'assets', 'inventory',
        'devices', 'tickets', 'onboarding', 'onboarding_tasks',
        'software_access_requests', 'purchase_requests', 'company_knowledge', 'conversations'
    ] LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_%s_updated_at ON %I;', tbl, tbl);
        EXECUTE format('CREATE TRIGGER trg_%s_updated_at BEFORE UPDATE ON %I FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();', tbl, tbl);
    END LOOP;
END $$;

-- Atomic asset allocation function to avoid race conditions
CREATE OR REPLACE FUNCTION allocate_asset_atomic(
    p_asset_id UUID,
    p_employee_id UUID,
    p_allocated_by UUID,
    p_notes TEXT DEFAULT NULL
)
RETURNS JSONB
LANGUAGE plpgsql
AS $$
DECLARE
    v_asset assets%ROWTYPE;
    v_alloc_id UUID;
BEGIN
    SELECT * INTO v_asset FROM assets WHERE id = p_asset_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Asset not found');
    END IF;
    IF v_asset.status <> 'available' THEN
        RETURN jsonb_build_object('ok', false, 'error', format('Asset %s is currently %s', v_asset.asset_tag, v_asset.status));
    END IF;

    UPDATE assets
    SET status = 'assigned', assigned_employee_id = p_employee_id, updated_at = NOW()
    WHERE id = p_asset_id;

    INSERT INTO asset_allocations (asset_id, employee_id, allocated_by_employee_id, status, notes)
    VALUES (p_asset_id, p_employee_id, p_allocated_by, 'allocated', p_notes)
    RETURNING id INTO v_alloc_id;

    RETURN jsonb_build_object('ok', true, 'allocation_id', v_alloc_id, 'asset_tag', v_asset.asset_tag);
END;
$$;

-- Realtime publications (enable safely in Supabase)
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_publication WHERE pubname = 'supabase_realtime') THEN
        ALTER PUBLICATION supabase_realtime ADD TABLE tickets, devices, assets, inventory, onboarding, notifications, activity_logs, approval_requests;
    END IF;
EXCEPTION WHEN duplicate_object THEN
    NULL;
END $$;
