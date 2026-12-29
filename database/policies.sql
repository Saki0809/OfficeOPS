-- OfficeOps AI - Row Level Security Policies for Supabase
-- Run after schema.sql
-- Note: The FastAPI backend uses SUPABASE_SERVICE_ROLE_KEY strictly server-side
-- and enforces role-based authorization on every endpoint. These RLS policies protect
-- direct client access via anon/authenticated keys.

ALTER TABLE departments ENABLE ROW LEVEL SECURITY;
ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE employees ENABLE ROW LEVEL SECURITY;
ALTER TABLE technicians ENABLE ROW LEVEL SECURITY;
ALTER TABLE assets ENABLE ROW LEVEL SECURITY;
ALTER TABLE inventory ENABLE ROW LEVEL SECURITY;
ALTER TABLE devices ENABLE ROW LEVEL SECURITY;
ALTER TABLE device_heartbeats ENABLE ROW LEVEL SECURITY;
ALTER TABLE tickets ENABLE ROW LEVEL SECURITY;
ALTER TABLE ticket_comments ENABLE ROW LEVEL SECURITY;
ALTER TABLE asset_allocations ENABLE ROW LEVEL SECURITY;
ALTER TABLE onboarding ENABLE ROW LEVEL SECURITY;
ALTER TABLE onboarding_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE software_access_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE purchase_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE approval_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE activity_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE company_knowledge ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversation_messages ENABLE ROW LEVEL SECURITY;

-- Helper functions
CREATE OR REPLACE FUNCTION current_app_role()
RETURNS TEXT AS $$
    SELECT role FROM profiles WHERE auth_user_id = auth.uid() LIMIT 1;
$$ LANGUAGE sql STABLE SECURITY DEFINER;

CREATE OR REPLACE FUNCTION current_employee_id()
RETURNS UUID AS $$
    SELECT e.id
    FROM employees e
    JOIN profiles p ON e.profile_id = p.id
    WHERE p.auth_user_id = auth.uid()
    LIMIT 1;
$$ LANGUAGE sql STABLE SECURITY DEFINER;

-- Departments & published knowledge are readable by all authenticated users
CREATE POLICY departments_read_auth ON departments FOR SELECT TO authenticated USING (true);
CREATE POLICY knowledge_read_published ON company_knowledge FOR SELECT TO authenticated
    USING (is_published = true OR current_app_role() IN ('admin', 'hr'));
CREATE POLICY knowledge_admin_write ON company_knowledge FOR ALL TO authenticated
    USING (current_app_role() = 'admin') WITH CHECK (current_app_role() = 'admin');

-- Profiles
CREATE POLICY profiles_self_or_admin ON profiles FOR SELECT TO authenticated
    USING (auth_user_id = auth.uid() OR current_app_role() IN ('admin', 'hr'));
CREATE POLICY profiles_self_update ON profiles FOR UPDATE TO authenticated
    USING (auth_user_id = auth.uid()) WITH CHECK (auth_user_id = auth.uid());

-- Employees
CREATE POLICY employees_read_policy ON employees FOR SELECT TO authenticated
    USING (id = current_employee_id() OR current_app_role() IN ('admin', 'hr', 'technician'));
CREATE POLICY employees_hr_admin_write ON employees FOR ALL TO authenticated
    USING (current_app_role() IN ('admin', 'hr')) WITH CHECK (current_app_role() IN ('admin', 'hr'));

-- Technicians
CREATE POLICY technicians_read_auth ON technicians FOR SELECT TO authenticated USING (true);

-- Assets
CREATE POLICY assets_read_policy ON assets FOR SELECT TO authenticated
    USING (assigned_employee_id = current_employee_id() OR current_app_role() IN ('admin', 'technician', 'hr'));
CREATE POLICY assets_admin_write ON assets FOR ALL TO authenticated
    USING (current_app_role() = 'admin') WITH CHECK (current_app_role() = 'admin');

-- Inventory
CREATE POLICY inventory_read_staff ON inventory FOR SELECT TO authenticated
    USING (current_app_role() IN ('admin', 'hr', 'technician'));
CREATE POLICY inventory_admin_write ON inventory FOR ALL TO authenticated
    USING (current_app_role() = 'admin') WITH CHECK (current_app_role() = 'admin');

-- Devices & heartbeats
CREATE POLICY devices_read_policy ON devices FOR SELECT TO authenticated
    USING (assigned_employee_id = current_employee_id() OR current_app_role() IN ('admin', 'technician'));
CREATE POLICY heartbeats_read_policy ON device_heartbeats FOR SELECT TO authenticated
    USING (
        current_app_role() IN ('admin', 'technician')
        OR EXISTS (SELECT 1 FROM devices d WHERE d.id = device_id AND d.assigned_employee_id = current_employee_id())
    );

-- Tickets
CREATE POLICY tickets_read_policy ON tickets FOR SELECT TO authenticated
    USING (
        employee_id = current_employee_id()
        OR current_app_role() = 'admin'
        OR (current_app_role() = 'technician' AND assigned_technician_id IN (
            SELECT id FROM technicians WHERE employee_id = current_employee_id()
        ))
    );
CREATE POLICY tickets_insert_own ON tickets FOR INSERT TO authenticated
    WITH CHECK (employee_id = current_employee_id() OR current_app_role() = 'admin');
CREATE POLICY tickets_update_staff ON tickets FOR UPDATE TO authenticated
    USING (current_app_role() IN ('admin', 'technician'));

-- Ticket comments
CREATE POLICY comments_read_policy ON ticket_comments FOR SELECT TO authenticated
    USING (
        current_app_role() IN ('admin', 'technician')
        OR (NOT is_internal AND EXISTS (SELECT 1 FROM tickets t WHERE t.id = ticket_id AND t.employee_id = current_employee_id()))
    );

-- Asset allocations
CREATE POLICY allocations_read_policy ON asset_allocations FOR SELECT TO authenticated
    USING (employee_id = current_employee_id() OR current_app_role() IN ('admin', 'hr'));

-- Onboarding
CREATE POLICY onboarding_hr_admin ON onboarding FOR ALL TO authenticated
    USING (current_app_role() IN ('admin', 'hr')) WITH CHECK (current_app_role() IN ('admin', 'hr'));
CREATE POLICY onboarding_tasks_hr_admin ON onboarding_tasks FOR ALL TO authenticated
    USING (current_app_role() IN ('admin', 'hr')) WITH CHECK (current_app_role() IN ('admin', 'hr'));

-- Software access requests
CREATE POLICY software_req_read ON software_access_requests FOR SELECT TO authenticated
    USING (employee_id = current_employee_id() OR current_app_role() IN ('admin', 'hr'));

-- Purchase & approval requests
CREATE POLICY purchase_req_staff ON purchase_requests FOR SELECT TO authenticated
    USING (current_app_role() IN ('admin', 'hr'));
CREATE POLICY approvals_staff ON approval_requests FOR SELECT TO authenticated
    USING (requested_by_employee_id = current_employee_id() OR current_app_role() IN ('admin', 'hr'));

-- Notifications & activity logs
CREATE POLICY notifications_own ON notifications FOR SELECT TO authenticated
    USING (employee_id = current_employee_id() OR target_role = current_app_role() OR current_app_role() = 'admin');
CREATE POLICY activity_logs_admin ON activity_logs FOR SELECT TO authenticated
    USING (current_app_role() IN ('admin', 'hr', 'technician'));

-- Conversations
CREATE POLICY conversations_own ON conversations FOR ALL TO authenticated
    USING (employee_id = current_employee_id() OR current_app_role() = 'admin')
    WITH CHECK (employee_id = current_employee_id() OR current_app_role() = 'admin');
CREATE POLICY conv_messages_own ON conversation_messages FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM conversations c WHERE c.id = conversation_id AND (c.employee_id = current_employee_id() OR current_app_role() = 'admin')));
