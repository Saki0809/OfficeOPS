import React, { useEffect, useState } from 'react';
import { Boxes, AlertTriangle, Check, X, Download } from 'lucide-react';
import api from '../services/api';
import StatusBadge from '../components/StatusBadge';
import { useAuth } from '../context/AuthContext';
import { exportToCsv } from '../utils/exportCsv';

export default function InventoryPage() {
  const { user } = useAuth();
  const [inventory, setInventory] = useState([]);
  const [purchaseRequests, setPurchaseRequests] = useState([]);
  const [approvals, setApprovals] = useState([]);

  const load = async () => {
    const { data } = await api.get('/api/inventory');
    setInventory(data.inventory || []);
    setPurchaseRequests(data.purchase_requests || []);
    setApprovals(data.approvals || []);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const adjustStock = async (item, delta) => {
    const nextQty = Math.max(0, item.quantity + delta);
    await api.patch(`/api/inventory/${item.id}`, { quantity: nextQty });
    load();
  };

  const decideApproval = async (approvalId, decision) => {
    await api.post(`/api/inventory/approvals/${approvalId}/decide`, { decision, notes: `Decided by ${user?.full_name}` });
    load();
  };

  const canEdit = user?.role === 'admin' || user?.role === 'technician';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2.5">
            <Boxes className="h-6 w-6 text-amber-400" />
            Inventory & Procurement
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Live stock levels, automatic low-stock alerts, purchase requests, and approval queue.
          </p>
        </div>
        <button
          onClick={() =>
            exportToCsv('officeops-inventory.csv', inventory, [
              { key: 'sku', label: 'SKU' },
              { key: 'item_name', label: 'Item' },
              { key: 'category', label: 'Category' },
              { key: 'quantity', label: 'Quantity' },
              { key: 'min_stock_level', label: 'Min Stock' },
              { key: 'unit', label: 'Unit' },
              { key: 'location', label: 'Location' },
            ])
          }
          disabled={!inventory.length}
          className="btn-secondary"
        >
          <Download className="h-4 w-4" /> Export CSV
        </button>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[660px] text-left text-sm">
            <thead className="border-b border-slate-800 bg-[#0a0f1c] text-xs uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-5 py-3.5">SKU</th>
                <th className="px-5 py-3.5">Item</th>
                <th className="px-5 py-3.5">Location</th>
                <th className="px-5 py-3.5">Qty</th>
                <th className="px-5 py-3.5">Min Level</th>
                <th className="px-5 py-3.5">Status</th>
                {canEdit && <th className="px-5 py-3.5">Adjust</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {inventory.map((i) => (
                <tr key={i.id}>
                  <td className="px-5 py-3.5 font-mono text-xs text-slate-400">{i.sku}</td>
                  <td className="px-5 py-3.5 font-medium text-slate-100">{i.item_name}</td>
                  <td className="px-5 py-3.5 text-xs text-slate-400">{i.location}</td>
                  <td className="px-5 py-3.5 font-bold text-white">{i.quantity} {i.unit}</td>
                  <td className="px-5 py-3.5 text-xs text-slate-400">{i.min_stock_level}</td>
                  <td className="px-5 py-3.5">
                    {i.is_low_stock ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/15 border border-rose-500/30 px-2.5 py-0.5 text-[11px] font-medium text-rose-300">
                        <AlertTriangle className="h-3 w-3" /> Low Stock
                      </span>
                    ) : (
                      <StatusBadge value="healthy" />
                    )}
                  </td>
                  {canEdit && (
                    <td className="px-5 py-3.5 flex gap-1.5">
                      <button onClick={() => adjustStock(i, -1)} className="rounded-lg border border-slate-700 px-2 py-1 text-xs hover:bg-slate-800">-</button>
                      <button onClick={() => adjustStock(i, 1)} className="rounded-lg border border-slate-700 px-2 py-1 text-xs hover:bg-slate-800">+</button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Purchase Requests */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Purchase Requests</h2>
          {purchaseRequests.length === 0 ? (
            <p className="text-xs text-slate-500">No purchase requests yet.</p>
          ) : (
            <div className="space-y-2.5">
              {purchaseRequests.map((pr) => (
                <div key={pr.id} className="rounded-xl border border-slate-800 bg-[#090d16] p-3.5">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs text-blue-400">{pr.pr_number} · {pr.quantity}x {pr.item_name}</span>
                    <StatusBadge value={pr.status} />
                  </div>
                  <p className="text-xs text-slate-400 mt-1">{pr.reason}</p>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Approval Queue</h2>
          {approvals.length === 0 ? (
            <p className="text-xs text-slate-500">No pending approvals.</p>
          ) : (
            <div className="space-y-2.5">
              {approvals.map((ap) => (
                <div key={ap.id} className="rounded-xl border border-slate-800 bg-[#090d16] p-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-xs font-semibold text-slate-100">{ap.title}</div>
                    <StatusBadge value={ap.status} />
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1">{ap.summary}</p>
                  {ap.status === 'pending' && user?.role === 'admin' && (
                    <div className="mt-2.5 flex gap-2">
                      <button onClick={() => decideApproval(ap.id, 'approved')} className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1 text-xs text-white hover:bg-emerald-500">
                        <Check className="h-3 w-3" /> Approve
                      </button>
                      <button onClick={() => decideApproval(ap.id, 'rejected')} className="inline-flex items-center gap-1 rounded-lg bg-rose-600/80 px-2.5 py-1 text-xs text-white hover:bg-rose-500">
                        <X className="h-3 w-3" /> Reject
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
