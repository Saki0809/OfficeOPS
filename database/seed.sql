-- OfficeOps AI - Demo Seed Data
-- Run after schema.sql and policies.sql
-- Carefully crafted to power all three hackathon demonstrations out of the box:
--   Demo 1: Saketh's laptop has high RAM (92%) and 1 prior slow-performance ticket
--   Demo 2: Exactly 4 available laptops in inventory/assets for 5 new developers joining Monday
--   Demo 3: Registered devices ready for live psutil heartbeat monitoring

INSERT INTO departments (id, name, code, description, head_name, email, sla_hours) VALUES
    ('10000000-0000-0000-0000-000000000001', 'Engineering', 'ENG', 'Product development, backend, frontend, and platform engineering', 'Vikram Reddy', 'eng@officeops.internal', 12),
    ('10000000-0000-0000-0000-000000000002', 'IT Operations', 'IT', 'Hardware support, networks, endpoint security, and device monitoring', 'Ravi Kumar', 'it@officeops.internal', 4),
    ('10000000-0000-0000-0000-000000000003', 'Human Resources', 'HR', 'People operations, onboarding, policies, and employee experience', 'Priya Sharma', 'hr@officeops.internal', 24),
    ('10000000-0000-0000-0000-000000000004', 'Administration', 'ADM', 'Assets, inventory, procurement, and facilities', 'Anil Rao', 'admin@officeops.internal', 24),
    ('10000000-0000-0000-0000-000000000005', 'Design', 'DES', 'UI/UX design, brand systems, and user research', 'Meera Nair', 'design@officeops.internal', 24)
ON CONFLICT (code) DO NOTHING;

INSERT INTO profiles (id, email, full_name, role, preferred_language, avatar_initials) VALUES
    ('20000000-0000-0000-0000-000000000001', 'saketh@officeops.ai', 'Saketh Reddy', 'employee', 'auto', 'SR'),
    ('20000000-0000-0000-0000-000000000002', 'ravi.it@officeops.ai', 'Ravi Kumar', 'technician', 'te-IN', 'RK'),
    ('20000000-0000-0000-0000-000000000003', 'priya.hr@officeops.ai', 'Priya Sharma', 'hr', 'en-IN', 'PS'),
    ('20000000-0000-0000-0000-000000000004', 'admin@officeops.ai', 'Anil Rao', 'admin', 'en-IN', 'AR'),
    ('20000000-0000-0000-0000-000000000005', 'kiran.it@officeops.ai', 'Kiran Babu', 'technician', 'tenglish', 'KB'),
    ('20000000-0000-0000-0000-000000000006', 'ananya@officeops.ai', 'Ananya Verma', 'employee', 'en-IN', 'AV')
ON CONFLICT (email) DO NOTHING;

INSERT INTO employees (id, employee_code, profile_id, full_name, email, department_id, designation, joining_date, phone, location, status) VALUES
    ('30000000-0000-0000-0000-000000000001', 'EMP-101', '20000000-0000-0000-0000-000000000001', 'Saketh Reddy', 'saketh@officeops.ai', '10000000-0000-0000-0000-000000000001', 'Senior Software Engineer', '2024-03-15', '+91-9876543201', 'Hyderabad HQ - Floor 4', 'active'),
    ('30000000-0000-0000-0000-000000000002', 'EMP-102', '20000000-0000-0000-0000-000000000002', 'Ravi Kumar', 'ravi.it@officeops.ai', '10000000-0000-0000-0000-000000000002', 'Lead IT Support Engineer', '2023-06-01', '+91-9876543202', 'Hyderabad HQ - Floor 2', 'active'),
    ('30000000-0000-0000-0000-000000000003', 'EMP-103', '20000000-0000-0000-0000-000000000003', 'Priya Sharma', 'priya.hr@officeops.ai', '10000000-0000-0000-0000-000000000003', 'HR Operations Manager', '2022-11-10', '+91-9876543203', 'Hyderabad HQ - Floor 3', 'active'),
    ('30000000-0000-0000-0000-000000000004', 'EMP-104', '20000000-0000-0000-0000-000000000004', 'Anil Rao', 'admin@officeops.ai', '10000000-0000-0000-0000-000000000004', 'VP Operations & IT Admin', '2021-08-20', '+91-9876543204', 'Hyderabad HQ - Floor 5', 'active'),
    ('30000000-0000-0000-0000-000000000005', 'EMP-105', '20000000-0000-0000-0000-000000000005', 'Kiran Babu', 'kiran.it@officeops.ai', '10000000-0000-0000-0000-000000000002', 'Systems & Network Specialist', '2024-01-08', '+91-9876543205', 'Hyderabad HQ - Floor 2', 'active'),
    ('30000000-0000-0000-0000-000000000006', 'EMP-106', '20000000-0000-0000-0000-000000000006', 'Ananya Verma', 'ananya@officeops.ai', '10000000-0000-0000-0000-000000000005', 'Product Designer', '2024-07-01', '+91-9876543206', 'Hyderabad HQ - Floor 4', 'active'),
    ('30000000-0000-0000-0000-000000000007', 'EMP-107', NULL, 'Vikram Reddy', 'vikram@officeops.ai', '10000000-0000-0000-0000-000000000001', 'Engineering Director', '2021-05-03', '+91-9876543207', 'Hyderabad HQ - Floor 5', 'active'),
    ('30000000-0000-0000-0000-000000000008', 'EMP-108', NULL, 'Deepika Joshi', 'deepika@officeops.ai', '10000000-0000-0000-0000-000000000001', 'Frontend Developer', '2025-02-10', '+91-9876543208', 'Hyderabad HQ - Floor 4', 'active')
ON CONFLICT (employee_code) DO NOTHING;

INSERT INTO technicians (id, employee_id, skills, specialization, is_available, max_active_tickets, current_workload) VALUES
    ('40000000-0000-0000-0000-000000000001', '30000000-0000-0000-0000-000000000002', ARRAY['laptop_boot','slow_performance','hardware_replacement','software_install','app_crash','monitor','peripherals'], 'Hardware & Performance', TRUE, 6, 1),
    ('40000000-0000-0000-0000-000000000002', '30000000-0000-0000-0000-000000000005', ARRAY['network','software_install','app_crash','other','peripherals'], 'Networking & Software', TRUE, 6, 1)
ON CONFLICT (employee_id) DO NOTHING;

-- Assets: 3 assigned laptops + 4 available laptops (so onboarding 5 devs flags 1 short!) + 2 available monitors
INSERT INTO assets (id, asset_tag, name, category, brand, model, serial_number, status, assigned_employee_id, purchase_date, warranty_expiry, specs, notes) VALUES
    ('50000000-0000-0000-0000-000000000001', 'LAP-101', 'MacBook Pro 14 (M3)', 'laptop', 'Apple', 'MacBook Pro 14', 'C02YM001OPS', 'assigned', '30000000-0000-0000-0000-000000000001', '2024-03-10', '2027-03-10', 'M3 Pro, 16GB RAM, 512GB SSD', 'Primary dev laptop for Saketh Reddy'),
    ('50000000-0000-0000-0000-000000000002', 'LAP-102', 'Dell Latitude 5540', 'laptop', 'Dell', 'Latitude 5540', 'DL5540OPS02', 'assigned', '30000000-0000-0000-0000-000000000006', '2024-06-20', '2027-06-20', 'i7-1365U, 16GB RAM, 512GB SSD', 'Design team workstation'),
    ('50000000-0000-0000-0000-000000000003', 'LAP-103', 'ThinkPad X1 Carbon Gen 11', 'laptop', 'Lenovo', 'X1 Carbon G11', 'LNX1COPS03', 'assigned', '30000000-0000-0000-0000-000000000008', '2025-01-15', '2028-01-15', 'i7, 16GB RAM, 1TB SSD', 'Frontend dev machine'),
    ('50000000-0000-0000-0000-000000000004', 'LAP-201', 'ThinkPad T14 Gen 4', 'laptop', 'Lenovo', 'T14 Gen 4', 'LNT14OPS201', 'available', NULL, '2026-08-01', '2029-08-01', 'i7, 16GB RAM, 512GB SSD', 'Ready for onboarding allocation'),
    ('50000000-0000-0000-0000-000000000005', 'LAP-202', 'ThinkPad T14 Gen 4', 'laptop', 'Lenovo', 'T14 Gen 4', 'LNT14OPS202', 'available', NULL, '2026-08-01', '2029-08-01', 'i7, 16GB RAM, 512GB SSD', 'Ready for onboarding allocation'),
    ('50000000-0000-0000-0000-000000000006', 'LAP-203', 'Dell Latitude 5540', 'laptop', 'Dell', 'Latitude 5540', 'DL5540OPS203', 'available', NULL, '2026-09-12', '2029-09-12', 'i7, 16GB RAM, 512GB SSD', 'Ready for onboarding allocation'),
    ('50000000-0000-0000-0000-000000000007', 'LAP-204', 'Dell Latitude 5540', 'laptop', 'Dell', 'Latitude 5540', 'DL5540OPS204', 'available', NULL, '2026-09-12', '2029-09-12', 'i7, 16GB RAM, 512GB SSD', 'Ready for onboarding allocation'),
    ('50000000-0000-0000-0000-000000000008', 'MON-101', 'Dell UltraSharp 27" 4K', 'monitor', 'Dell', 'U2723QE', 'DLM27OPS101', 'available', NULL, '2026-04-01', '2029-04-01', '27-inch IPS 4K USB-C Hub', 'Available in IT store'),
    ('50000000-0000-0000-0000-000000000009', 'MON-102', 'Dell UltraSharp 27" 4K', 'monitor', 'Dell', 'U2723QE', 'DLM27OPS102', 'available', NULL, '2026-04-01', '2029-04-01', '27-inch IPS 4K USB-C Hub', 'Available in IT store'),
    ('50000000-0000-0000-0000-000000000010', 'MON-103', 'LG 27" QHD Ergo', 'monitor', 'LG', '27QN880', 'LGM27OPS103', 'assigned', '30000000-0000-0000-0000-000000000006', '2025-03-01', '2028-03-01', '27-inch QHD USB-C', 'Assigned to Ananya Verma'),
    ('50000000-0000-0000-0000-000000000011', 'HST-101', 'Jabra Evolve2 65', 'headset', 'Jabra', 'Evolve2 65', 'JBR65OPS101', 'available', NULL, '2026-02-10', '2028-02-10', 'Wireless ANC headset', 'Available'),
    ('50000000-0000-0000-0000-000000000012', 'KBD-101', 'Keychron K2 Pro', 'keyboard', 'Keychron', 'K2 Pro', 'KCK2OPS101', 'under_maintenance', NULL, '2024-09-01', '2026-09-01', 'Mechanical Wireless', 'Keycap switch replacement')
ON CONFLICT (asset_tag) DO NOTHING;

INSERT INTO inventory (id, sku, item_name, category, quantity, min_stock_level, unit, unit_cost_inr, location) VALUES
    ('60000000-0000-0000-0000-000000000001', 'INV-LAP-01', 'Developer Laptops (16GB/512GB)', 'laptop', 4, 3, 'units', 95000, 'IT Store - Rack A'),
    ('60000000-0000-0000-0000-000000000002', 'INV-MON-01', '27-inch 4K USB-C Monitors', 'monitor', 2, 3, 'units', 32000, 'IT Store - Rack B'),
    ('60000000-0000-0000-0000-000000000003', 'INV-KBD-01', 'Wireless Keyboards', 'keyboard', 9, 4, 'units', 3500, 'IT Store - Cabinet C'),
    ('60000000-0000-0000-0000-000000000004', 'INV-MOU-01', 'Ergonomic Wireless Mouse', 'mouse', 12, 5, 'units', 2200, 'IT Store - Cabinet C'),
    ('60000000-0000-0000-0000-000000000005', 'INV-ETH-01', 'Cat6 Ethernet Cables (3m)', 'ethernet_cable', 18, 10, 'cables', 450, 'IT Store - Bin 4'),
    ('60000000-0000-0000-0000-000000000006', 'INV-CHG-01', 'USB-C 100W Laptop Chargers', 'charger', 1, 3, 'units', 4200, 'IT Store - Cabinet D'),
    ('60000000-0000-0000-0000-000000000007', 'INV-HST-01', 'Noise-Cancelling Headsets', 'headset', 3, 2, 'units', 11500, 'IT Store - Rack B')
ON CONFLICT (sku) DO NOTHING;

-- Devices: Saketh's laptop shows Warning/Critical RAM 92% for Demo 1
INSERT INTO devices (id, device_identifier, hostname, asset_id, assigned_employee_id, os_info, cpu_percent, ram_percent, disk_percent, available_memory_gb, network_connected, health_status, last_heartbeat, is_real_agent) VALUES
    ('70000000-0000-0000-0000-000000000001', 'DEV-SAKETH-LAP101', 'saketh-mbp14', '50000000-0000-0000-0000-000000000001', '30000000-0000-0000-0000-000000000001', 'Windows 11 / macOS Dev', 68.4, 92.1, 74.5, 1.3, TRUE, 'critical', NOW() - INTERVAL '2 minutes', FALSE),
    ('70000000-0000-0000-0000-000000000002', 'DEV-ANANYA-LAP102', 'ananya-lat5540', '50000000-0000-0000-0000-000000000002', '30000000-0000-0000-0000-000000000006', 'Windows 11 Pro', 34.2, 58.6, 51.0, 6.6, TRUE, 'healthy', NOW() - INTERVAL '1 minute', FALSE),
    ('70000000-0000-0000-0000-000000000003', 'DEV-DEEPIKA-LAP103', 'deepika-x1c', '50000000-0000-0000-0000-000000000003', '30000000-0000-0000-0000-000000000008', 'Ubuntu 24.04 LTS', 41.0, 79.3, 62.4, 3.3, TRUE, 'warning', NOW() - INTERVAL '45 seconds', FALSE),
    ('70000000-0000-0000-0000-000000000004', 'DEV-KIOSK-IT01', 'it-bench-01', NULL, '30000000-0000-0000-0000-000000000002', 'Windows 11 Pro', 0.0, 0.0, 0.0, 0.0, FALSE, 'offline', NOW() - INTERVAL '42 minutes', FALSE)
ON CONFLICT (device_identifier) DO NOTHING;

-- Tickets: Saketh has 1 prior slow-performance ticket for Demo 1
INSERT INTO tickets (id, ticket_number, employee_id, department_id, title, description, category, priority, assigned_technician_id, device_id, status, resolution_notes, source, resolved_at, created_at) VALUES
    ('80000000-0000-0000-0000-000000000001', 'TKT-1001', '30000000-0000-0000-0000-000000000001', '10000000-0000-0000-0000-000000000001', 'Laptop running slow during Docker builds', 'System slows down noticeably with multiple IDE windows and Docker containers.', 'slow_performance', 'medium', '40000000-0000-0000-0000-000000000001', '70000000-0000-0000-0000-000000000001', 'resolved', 'Cleared Docker build cache and restarted background indexing service. Recommended RAM upgrade if issue recurs.', 'web', NOW() - INTERVAL '5 days', NOW() - INTERVAL '7 days'),
    ('80000000-0000-0000-0000-000000000002', 'TKT-1002', '30000000-0000-0000-0000-000000000006', '10000000-0000-0000-0000-000000000005', 'Figma desktop app crashing on export', 'App exits unexpectedly when exporting large 4K frames.', 'app_crash', 'high', '40000000-0000-0000-0000-000000000002', '70000000-0000-0000-0000-000000000002', 'in_progress', NULL, 'voice_agent', NULL, NOW() - INTERVAL '1 day'),
    ('80000000-0000-0000-0000-000000000003', 'TKT-1003', '30000000-0000-0000-0000-000000000008', '10000000-0000-0000-0000-000000000001', 'VPN disconnects intermittently on Floor 4', 'Office VPN drops every 20-30 minutes during calls.', 'network', 'high', '40000000-0000-0000-0000-000000000002', '70000000-0000-0000-0000-000000000003', 'assigned', NULL, 'web', NULL, NOW() - INTERVAL '6 hours')
ON CONFLICT (ticket_number) DO NOTHING;

INSERT INTO company_knowledge (title, category, content, tags, updated_by_name) VALUES
    ('Laptop Request & Replacement Policy', 'asset_policy', 'Full-time employees are eligible for one primary laptop refreshed every 36 months. If a laptop shows recurring performance issues (2 or more tickets within 30 days) or critical RAM/disk utilization over 90%, IT may recommend a RAM upgrade or hardware replacement. Replacement laptops above INR 80,000 require Operations Admin approval.', ARRAY['laptop','replacement','policy','upgrade'], 'Anil Rao'),
    ('Extra Monitor Allocation Policy', 'asset_policy', 'Engineering, Design, and Analytics employees may request one secondary 27-inch monitor via OfficeOps Voice Assistant. Inventory is checked live before creating an allocation request. If stock is available, IT Operations approves and fulfills within 1 business day; otherwise a purchase request is queued.', ARRAY['monitor','allocation','display'], 'Anil Rao'),
    ('IT Support SLA & Priority Guidelines', 'it_policy', 'Critical priority (complete work stoppage, laptop won''t boot, RAM >90% recurring): 2-hour response. High priority (network outages, app crashes): 4-hour response. Medium priority (slow performance, monitor issues): 12-hour response. Low priority (accessories, general queries): 24-hour response.', ARRAY['sla','priority','tickets','support'], 'Ravi Kumar'),
    ('Developer Onboarding Checklist Standard', 'onboarding', 'Every joining software developer requires: (1) Employee account request, (2) Laptop allocation (16GB RAM minimum), (3) Email access request, (4) GitHub, Jira, Slack & VPN software access requests, (5) ID card request, (6) Department introduction, (7) Orientation session, and (8) Asset acknowledgement. External accounts are tracked as provisioning requests pending IT execution.', ARRAY['onboarding','developer','checklist','hr'], 'Priya Sharma'),
    ('Slow Laptop Troubleshooting Steps', 'troubleshooting', 'Before replacing hardware: 1) Check live CPU/RAM/Disk heartbeat telemetry. 2) Verify if previous performance tickets exist in the last 30 days. 3) Close high-memory browser tabs and Docker containers. 4) Restart the device and check pending OS updates. 5) Escalate to Hardware & Performance technician if RAM stays above 85%.', ARRAY['slow','laptop','ram','troubleshooting'], 'Ravi Kumar'),
    ('Procurement & Approval Rules', 'approval_rules', 'Purchase requests require explicit user confirmation and Admin approval before ordering. Low-stock alerts trigger automatically whenever item quantity is at or below minimum stock level. Single-item accessory allocations under INR 5,000 can be approved by IT leads; laptop purchases always require VP Operations approval.', ARRAY['approval','purchase','procurement','low-stock'], 'Anil Rao'),
    ('Software Access Request Procedure', 'software_access', 'Employees and HR can request access to GitHub, Jira, Figma, Slack, AWS, and VPN through OfficeOps. Requests are logged with justification and routed to IT Security. Provisioning is represented as a tracked request and fulfilled after manager approval.', ARRAY['software','access','github','jira','vpn'], 'Ravi Kumar')
ON CONFLICT DO NOTHING;

INSERT INTO notifications (employee_id, target_role, title, message, severity, category, link_path) VALUES
    ('30000000-0000-0000-0000-000000000001', 'employee', 'High RAM usage detected', 'Your assigned laptop (LAP-101) last reported 92.1% RAM utilization.', 'critical', 'device', '/devices'),
    ('30000000-0000-0000-0000-000000000004', 'admin', 'Low stock: USB-C 100W Chargers', 'Only 1 unit remaining (minimum stock level: 3).', 'warning', 'inventory', '/inventory'),
    ('30000000-0000-0000-0000-000000000004', 'admin', 'Low stock: 27-inch 4K Monitors', '2 units remaining (minimum stock level: 3).', 'warning', 'inventory', '/inventory'),
    ('30000000-0000-0000-0000-000000000002', 'technician', 'Device offline: it-bench-01', 'Last heartbeat exceeded configured offline threshold.', 'warning', 'device', '/devices');

INSERT INTO activity_logs (actor_name, action_type, entity_type, entity_id, description) VALUES
    ('System Monitor', 'device_alert', 'device', 'DEV-SAKETH-LAP101', 'High RAM alert (92.1%) recorded on saketh-mbp14 (LAP-101).'),
    ('Ravi Kumar', 'ticket_resolved', 'ticket', 'TKT-1001', 'Resolved prior slow performance ticket for Saketh Reddy.'),
    ('System Monitor', 'device_offline', 'device', 'DEV-KIOSK-IT01', 'it-bench-01 marked offline after missing heartbeats.'),
    ('OfficeOps AI', 'ticket_created', 'ticket', 'TKT-1002', 'Created high-priority crash ticket for Ananya Verma via Voice Agent.');
