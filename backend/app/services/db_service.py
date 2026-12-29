"""
Unified database service for OfficeOps AI.
Uses Supabase PostgreSQL when SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are set;
falls back to the clearly labeled LocalStore (SQLite) for zero-config hackathon development.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.config import get_settings
from app.services.local_store import LocalStore
from app.utils.helpers import evaluate_device_health, new_uuid, parse_iso, utcnow_iso

logger = logging.getLogger("officeops.db")


class DatabaseService:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.mode = "local_dev"
        self.supabase = None
        self.local: LocalStore | None = None

        if self.settings.is_supabase_configured:
            try:
                from supabase import create_client
                self.supabase = create_client(self.settings.supabase_url, self.settings.supabase_service_role_key)
                self.mode = "supabase"
                logger.info("Connected to Supabase PostgreSQL.")
            except Exception as exc:
                logger.warning("Failed to initialize Supabase client (%s). Falling back to local SQLite store.", exc)
                self.local = LocalStore(self.settings.local_db_path)
        else:
            logger.info("Supabase credentials not set. Using LocalStore SQLite dev DB: %s", self.settings.local_db_path)
            self.local = LocalStore(self.settings.local_db_path)

    # ---------- Helpers ----------
    def _is_local(self) -> bool:
        return self.mode == "local_dev" and self.local is not None

    def next_code(self, table: str, column: str, prefix: str, start: int = 1001) -> str:
        if self._is_local():
            return self.local.next_sequence_code(table, column, prefix, start)
        res = self.supabase.table(table).select(column).execute()
        max_num = start - 1
        for r in res.data or []:
            val = str(r.get(column) or "")
            if val.startswith(prefix) and val[len(prefix):].isdigit():
                max_num = max(max_num, int(val[len(prefix):]))
        return f"{prefix}{max_num + 1}"

    def list_rows(self, table: str, filters: dict[str, Any] | None = None, order_by: str | None = None, desc: bool = False) -> list[dict[str, Any]]:
        if self._is_local():
            sql = f"SELECT * FROM {table}"
            params: list[Any] = []
            if filters:
                clauses = []
                for k, v in filters.items():
                    if v is None:
                        clauses.append(f"{k} IS NULL")
                    else:
                        clauses.append(f"{k} = ?")
                        params.append(1 if isinstance(v, bool) and v else (0 if isinstance(v, bool) else v))
                if clauses:
                    sql += " WHERE " + " AND ".join(clauses)
            if order_by:
                sql += f" ORDER BY {order_by} {'DESC' if desc else 'ASC'}"
            return self.local.fetch_all(sql, tuple(params))

        q = self.supabase.table(table).select("*")
        if filters:
            for k, v in filters.items():
                if v is None:
                    q = q.is_(k, "null")
                else:
                    q = q.eq(k, v)
        if order_by:
            q = q.order(order_by, desc=desc)
        return q.execute().data or []

    def get_by_id(self, table: str, row_id: str) -> dict[str, Any] | None:
        rows = self.list_rows(table, {"id": row_id})
        return rows[0] if rows else None

    def get_one(self, table: str, filters: dict[str, Any]) -> dict[str, Any] | None:
        rows = self.list_rows(table, filters)
        return rows[0] if rows else None

    def insert_row(self, table: str, data: dict[str, Any]) -> dict[str, Any]:
        if self._is_local():
            return self.local.insert(table, data)
        res = self.supabase.table(table).insert(data).execute()
        return res.data[0]

    def update_row(self, table: str, row_id: str, data: dict[str, Any]) -> dict[str, Any] | None:
        if self._is_local():
            return self.local.update(table, row_id, data)
        res = self.supabase.table(table).update(data).eq("id", row_id).execute()
        return res.data[0] if res.data else None

    # ---------- Enriched Domain Queries ----------
    def refresh_offline_devices(self) -> list[dict[str, Any]]:
        """Mark devices offline when heartbeat exceeds configured DEVICE_OFFLINE_SECONDS.
        Generates an activity event + notification only when transitioning into offline.
        """
        threshold = self.settings.device_offline_seconds
        now = datetime.now(timezone.utc)
        devices = self.list_rows("devices")
        newly_offline: list[dict[str, Any]] = []
        for dev in devices:
            last_hb = parse_iso(dev.get("last_heartbeat"))
            if not last_hb:
                continue
            age_seconds = (now - last_hb).total_seconds()
            is_stale = age_seconds > threshold
            # Keep demo seeded non-real-agent devices showing their health unless explicitly marked offline
            if not dev.get("is_real_agent"):
                if dev["health_status"] != "offline" and dev["device_identifier"] == "DEV-KIOSK-IT01":
                    self.update_row("devices", dev["id"], {"health_status": "offline", "network_connected": False})
                continue
            if is_stale and dev.get("health_status") != "offline":
                updated = self.update_row(
                    "devices",
                    dev["id"],
                    {"health_status": "offline", "network_connected": False},
                )
                if updated:
                    newly_offline.append(updated)
                    self.log_activity(
                        actor_name="Device Monitor",
                        action_type="device_offline",
                        entity_type="device",
                        entity_id=dev["device_identifier"],
                        description=f"Device {dev['hostname']} ({dev['device_identifier']}) went offline. Last heartbeat: {dev['last_heartbeat']}.",
                    )
                    self.create_notification(
                        title=f"Device offline: {dev['hostname']}",
                        message=f"No heartbeat received for over {threshold}s (last seen {dev['last_heartbeat']}).",
                        severity="critical",
                        category="device",
                        target_role="technician",
                        link_path="/devices",
                    )
        return newly_offline

    def get_enriched_devices(self) -> list[dict[str, Any]]:
        self.refresh_offline_devices()
        devices = self.list_rows("devices", order_by="hostname")
        employees = {e["id"]: e for e in self.list_rows("employees")}
        assets = {a["id"]: a for a in self.list_rows("assets")}
        now = datetime.now(timezone.utc)
        out = []
        for d in devices:
            emp = employees.get(d.get("assigned_employee_id") or "")
            asset = assets.get(d.get("asset_id") or "")
            last_hb = parse_iso(d.get("last_heartbeat"))
            age_s = round((now - last_hb).total_seconds(), 1) if last_hb else None
            is_fresh = age_s is not None and (age_s <= self.settings.device_offline_seconds or not d.get("is_real_agent") and d.get("health_status") != "offline")
            out.append({
                **d,
                "employee_name": emp["full_name"] if emp else "Unassigned",
                "employee_email": emp["email"] if emp else None,
                "asset_tag": asset["asset_tag"] if asset else None,
                "asset_name": asset["name"] if asset else None,
                "heartbeat_age_seconds": age_s,
                "is_fresh": is_fresh,
            })
        return out

    def record_heartbeat(self, payload: dict[str, Any]) -> dict[str, Any]:
        dev_identifier = payload["device_identifier"].strip()
        existing = self.get_one("devices", {"device_identifier": dev_identifier})
        cpu = float(payload["cpu_percent"])
        ram = float(payload["ram_percent"])
        disk = float(payload["disk_percent"])
        avail_mem = float(payload.get("available_memory_gb") or 0)
        net_ok = bool(payload.get("network_connected", True))
        ts = payload.get("timestamp") or utcnow_iso()

        health = evaluate_device_health(
            cpu,
            ram,
            disk,
            net_ok,
            cpu_warn=self.settings.device_cpu_warning,
            cpu_crit=self.settings.device_cpu_critical,
            ram_warn=self.settings.device_ram_warning,
            ram_crit=self.settings.device_ram_critical,
            disk_warn=self.settings.device_disk_warning,
            disk_crit=self.settings.device_disk_critical,
        )

        was_offline = False
        if existing:
            was_offline = existing.get("health_status") == "offline"
            device = self.update_row(
                "devices",
                existing["id"],
                {
                    "hostname": payload.get("hostname") or existing["hostname"],
                    "os_info": payload.get("os_info") or existing.get("os_info"),
                    "cpu_percent": cpu,
                    "ram_percent": ram,
                    "disk_percent": disk,
                    "available_memory_gb": avail_mem,
                    "network_connected": net_ok,
                    "health_status": health,
                    "last_heartbeat": ts,
                    "is_real_agent": True,
                },
            )
        else:
            emp_id = None
            if payload.get("assigned_employee_email"):
                emp = self.get_one("employees", {"email": payload["assigned_employee_email"]})
                emp_id = emp["id"] if emp else None
            device = self.insert_row(
                "devices",
                {
                    "device_identifier": dev_identifier,
                    "hostname": payload.get("hostname") or dev_identifier,
                    "assigned_employee_id": emp_id,
                    "os_info": payload.get("os_info") or "Unknown OS",
                    "cpu_percent": cpu,
                    "ram_percent": ram,
                    "disk_percent": disk,
                    "available_memory_gb": avail_mem,
                    "network_connected": net_ok,
                    "health_status": health,
                    "last_heartbeat": ts,
                    "is_real_agent": True,
                },
            )

        self.insert_row(
            "device_heartbeats",
            {
                "device_id": device["id"],
                "cpu_percent": cpu,
                "ram_percent": ram,
                "disk_percent": disk,
                "available_memory_gb": avail_mem,
                "network_connected": net_ok,
                "health_status": health,
                "recorded_at": ts,
            },
        )

        if was_offline:
            self.log_activity(
                actor_name="Device Monitor",
                action_type="device_recovered",
                entity_type="device",
                entity_id=dev_identifier,
                description=f"Device {device['hostname']} recovered and is now {health} (CPU {cpu}%, RAM {ram}%, Disk {disk}%).",
            )
            self.create_notification(
                title=f"Device recovered: {device['hostname']}",
                message=f"Heartbeat restored. Status is now {health} (RAM {ram}%, CPU {cpu}%).",
                severity="success",
                category="device",
                target_role="technician",
                link_path="/devices",
            )
        elif health == "critical":
            self.log_activity(
                actor_name="Device Monitor",
                action_type="device_alert",
                entity_type="device",
                entity_id=dev_identifier,
                description=f"Critical health on {device['hostname']}: CPU {cpu}%, RAM {ram}%, Disk {disk}%.",
            )
        return device

    def get_enriched_employees(self) -> list[dict[str, Any]]:
        employees = self.list_rows("employees", order_by="full_name")
        depts = {d["id"]: d for d in self.list_rows("departments")}
        profiles = {p["id"]: p for p in self.list_rows("profiles")}
        out = []
        for e in employees:
            dept = depts.get(e.get("department_id") or "")
            prof = profiles.get(e.get("profile_id") or "")
            out.append({
                **e,
                "department_name": dept["name"] if dept else "Unassigned",
                "department_code": dept["code"] if dept else "",
                "role": prof["role"] if prof else "employee",
            })
        return out

    def get_enriched_tickets(self, employee_id: str | None = None, status: str | None = None, priority: str | None = None) -> list[dict[str, Any]]:
        filters: dict[str, Any] = {}
        if employee_id:
            filters["employee_id"] = employee_id
        if status:
            filters["status"] = status
        if priority:
            filters["priority"] = priority
        tickets = self.list_rows("tickets", filters=filters, order_by="created_at", desc=True)
        employees = {e["id"]: e for e in self.list_rows("employees")}
        depts = {d["id"]: d for d in self.list_rows("departments")}
        techs = {t["id"]: t for t in self.list_rows("technicians")}
        devices = {dv["id"]: dv for dv in self.list_rows("devices")}
        out = []
        for t in tickets:
            emp = employees.get(t.get("employee_id") or "")
            dept = depts.get(t.get("department_id") or "")
            tech = techs.get(t.get("assigned_technician_id") or "")
            tech_emp = employees.get(tech.get("employee_id") or "") if tech else None
            dev = devices.get(t.get("device_id") or "")
            out.append({
                **t,
                "employee_name": emp["full_name"] if emp else "Unknown",
                "employee_email": emp["email"] if emp else None,
                "department_name": dept["name"] if dept else "IT Operations",
                "technician_name": tech_emp["full_name"] if tech_emp else None,
                "device_hostname": dev["hostname"] if dev else None,
                "device_health": dev["health_status"] if dev else None,
            })
        return out

    def get_enriched_assets(self, category: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
        filters: dict[str, Any] = {}
        if category:
            filters["category"] = category
        if status:
            filters["status"] = status
        assets = self.list_rows("assets", filters=filters, order_by="asset_tag")
        employees = {e["id"]: e for e in self.list_rows("employees")}
        return [
            {
                **a,
                "assigned_employee_name": employees[a["assigned_employee_id"]]["full_name"]
                if a.get("assigned_employee_id") in employees
                else None,
            }
            for a in assets
        ]

    def get_enriched_onboarding(self) -> list[dict[str, Any]]:
        records = self.list_rows("onboarding", order_by="created_at", desc=True)
        depts = {d["id"]: d for d in self.list_rows("departments")}
        tasks = self.list_rows("onboarding_tasks")
        tasks_by_ob: dict[str, list[dict[str, Any]]] = {}
        for tk in tasks:
            tasks_by_ob.setdefault(tk["onboarding_id"], []).append(tk)
        out = []
        for r in records:
            ob_tasks = tasks_by_ob.get(r["id"], [])
            completed = sum(1 for tk in ob_tasks if tk["status"] == "completed")
            progress = int(round((completed / len(ob_tasks)) * 100)) if ob_tasks else r.get("progress_percent", 0)
            out.append({
                **r,
                "department_name": depts[r["department_id"]]["name"] if r.get("department_id") in depts else "Engineering",
                "tasks": ob_tasks,
                "tasks_total": len(ob_tasks),
                "tasks_completed": completed,
                "progress_percent": progress,
            })
        return out

    def allocate_asset_atomic(self, asset_id: str, employee_id: str, allocated_by: str | None, notes: str = "") -> dict[str, Any]:
        if self._is_local():
            return self.local.allocate_asset_tx(asset_id, employee_id, allocated_by, notes)
        try:
            res = self.supabase.rpc(
                "allocate_asset_atomic",
                {
                    "p_asset_id": asset_id,
                    "p_employee_id": employee_id,
                    "p_allocated_by": allocated_by,
                    "p_notes": notes,
                },
            ).execute()
            return res.data if isinstance(res.data, dict) else {"ok": False, "error": "Unexpected RPC response"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def search_knowledge(self, query: str, category: str | None = None) -> list[dict[str, Any]]:
        if not self._is_local() and query and query.strip():
            try:
                q = self.supabase.table("company_knowledge").select("*").eq("is_published", True)
                if category:
                    q = q.eq("category", category)
                q = q.text_search("search_vector", query.strip(), options={"config": "english", "type": "websearch"})
                fts_rows = q.execute().data or []
                if fts_rows:
                    return fts_rows
            except Exception:
                # Fall back to safe in-memory keyword scoring on published entries
                pass

        entries = self.list_rows("company_knowledge", {"is_published": True} if not category else {"is_published": True, "category": category})
        if not query or not query.strip():
            return entries
        terms = [t.lower().strip(".,?!;:'\"") for t in query.strip().split() if len(t.strip(".,?!;:'\"")) > 1]
        scored = []
        for entry in entries:
            hay = " ".join([
                entry.get("title", ""),
                entry.get("category", ""),
                entry.get("content", ""),
                " ".join(entry.get("tags") or []),
            ]).lower()
            score = sum(3 if term in entry.get("title", "").lower() else (1 if term in hay else 0) for term in terms)
            if score > 0:
                scored.append((score, entry))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [e for _, e in scored]

    def log_activity(
        self,
        actor_name: str,
        action_type: str,
        entity_type: str,
        entity_id: str | None,
        description: str,
        actor_employee_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return self.insert_row(
            "activity_logs",
            {
                "actor_employee_id": actor_employee_id,
                "actor_name": actor_name,
                "action_type": action_type,
                "entity_type": entity_type,
                "entity_id": str(entity_id) if entity_id else None,
                "description": description,
                "metadata": metadata or {},
            },
        )

    def create_notification(
        self,
        title: str,
        message: str,
        severity: str = "info",
        category: str = "system",
        employee_id: str | None = None,
        target_role: str | None = None,
        link_path: str | None = None,
    ) -> dict[str, Any]:
        return self.insert_row(
            "notifications",
            {
                "employee_id": employee_id,
                "target_role": target_role,
                "title": title,
                "message": message,
                "severity": severity,
                "category": category,
                "is_read": False,
                "link_path": link_path,
            },
        )

    def get_dashboard_overview(self) -> dict[str, Any]:
        self.refresh_offline_devices()
        employees = self.list_rows("employees")
        tickets = self.list_rows("tickets")
        assets = self.list_rows("assets")
        inventory = self.list_rows("inventory")
        devices = self.list_rows("devices")
        approvals = self.list_rows("approval_requests", {"status": "pending"})
        onboarding = self.list_rows("onboarding")
        purchase_reqs = self.list_rows("purchase_requests")

        active_tickets = sum(1 for t in tickets if t["status"] in ("open", "assigned", "in_progress", "waiting_for_employee"))
        open_tickets = sum(1 for t in tickets if t["status"] == "open")
        resolved_tickets = sum(1 for t in tickets if t["status"] in ("resolved", "closed"))
        low_stock_items = sum(1 for i in inventory if i["quantity"] <= i["min_stock_level"])
        online_devices = sum(1 for d in devices if d["health_status"] != "offline")
        offline_devices = sum(1 for d in devices if d["health_status"] == "offline")

        return {
            "total_employees": len(employees),
            "active_tickets": active_tickets,
            "open_tickets": open_tickets,
            "resolved_tickets": resolved_tickets,
            "total_tickets": len(tickets),
            "available_assets": sum(1 for a in assets if a["status"] == "available"),
            "assigned_assets": sum(1 for a in assets if a["status"] == "assigned"),
            "total_assets": len(assets),
            "low_stock_items": low_stock_items,
            "online_devices": online_devices,
            "offline_devices": offline_devices,
            "total_devices": len(devices),
            "pending_approvals": len(approvals) + sum(1 for p in purchase_reqs if p["status"] == "pending_approval"),
            "active_onboarding": len(onboarding),
            "data_mode": self.mode,
        }

    def get_dashboard_analytics(self) -> dict[str, Any]:
        tickets = self.get_enriched_tickets()
        assets = self.list_rows("assets")
        devices = self.get_enriched_devices()
        onboarding = self.get_enriched_onboarding()

        def count_by(items: list[dict[str, Any]], key: str, default: str = "Other") -> list[dict[str, Any]]:
            counts: dict[str, int] = {}
            for item in items:
                val = str(item.get(key) or default)
                counts[val] = counts.get(val, 0) + 1
            return [{"name": k, "value": v} for k, v in counts.items()]

        return {
            "tickets_by_department": count_by(tickets, "department_name"),
            "tickets_by_priority": count_by(tickets, "priority"),
            "tickets_by_status": count_by(tickets, "status"),
            "assets_by_status": count_by(assets, "status"),
            "assets_by_category": count_by(assets, "category"),
            "device_health_distribution": count_by(devices, "health_status"),
            "onboarding_completion": [
                {"name": o["candidate_name"], "progress": o["progress_percent"], "status": o["status"]}
                for o in onboarding[:8]
            ],
        }


db_service = DatabaseService()
