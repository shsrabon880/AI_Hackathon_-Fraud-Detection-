import React, { useEffect, useState } from "react";
import { Activity, Database, RefreshCw, Server } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";
import { formatLocalDateTime } from "../utils/dateTime";

interface ServiceItem {
  id: number;
  service_name: string;
  display_name: string;
  description: string;
  status: string;
  latency_ms: number;
  last_run_at: string;
  last_error: string | null;
  records_processed: number;
}

interface StorageTargetStatus {
  target: string;
  backend: string;
  indexed_vectors?: number;
  stored_objects?: number;
  local_documents?: number;
  local_kv_keys?: number;
  redis_connected?: boolean;
  neo4j_connected?: boolean;
  mongodb_connected?: boolean;
  connected?: boolean;
  details?: string;
}

export const ServicesPage: React.FC = () => {
  const { user } = useAuth();
  const [services, setServices] = useState<ServiceItem[]>([]);
  const [storageTargets, setStorageTargets] = useState<StorageTargetStatus[]>([]);

  const load = async () => {
    const [svcRes, storageRes] = await Promise.all([
      api.request<{ items: ServiceItem[] }>("/api/v1/services"),
      api.request<{ targets: StorageTargetStatus[] }>("/api/v1/storage/status").catch(() => ({ targets: [] })),
    ]);
    setServices(svcRes.items);
    setStorageTargets(storageRes.targets || []);
  };

  useEffect(() => {
    load();
  }, []);

  const runCheck = async (name: string) => {
    await api.request(`/api/v1/services/${name}/check`, { method: "POST" });
    await load();
  };

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-white">Services</h1>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4 fs-focus-group">
        {services.map((s) => (
          <div key={s.service_name} className="fs-focus-item bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 flex flex-col justify-between gap-4">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-lg bg-[#161f38] border border-[#283860] flex items-center justify-center">
                  <Server className="w-5 h-5 text-purple-400" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-white">{s.display_name}</h3>
                  <div className="text-[11px] font-mono text-slate-500">{s.service_name}</div>
                </div>
              </div>
              <span className="px-2 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-[11px] font-semibold">
                {s.status}
              </span>
            </div>

            <p className="text-xs text-slate-400 leading-relaxed">{s.description}</p>

            <div className="grid grid-cols-3 gap-2 text-[11px] bg-[#080c17] p-3 rounded-lg border border-[#182238]">
              <div>
                <div className="text-slate-400">Latency</div>
                <div className="font-mono font-semibold text-white">{s.latency_ms} ms</div>
              </div>
              <div>
                <div className="text-slate-400">Processed</div>
                <div className="font-mono font-semibold text-blue-300">{s.records_processed}</div>
              </div>
              <div>
                <div className="text-slate-400">Errors</div>
                <div className="font-semibold text-emerald-400">{s.last_error || "None"}</div>
              </div>
            </div>

            <div className="flex items-center justify-between pt-2 border-t border-[#182238] text-[11px]">
              <span className="text-slate-400 flex items-center gap-1">
                <Activity className="w-3.5 h-3.5 text-emerald-400" />
                {formatLocalDateTime(s.last_run_at, undefined, true)}
              </span>
              {user?.role === "admin" && (
                <button
                  type="button"
                  onClick={() => runCheck(s.service_name)}
                  className="px-2.5 py-1 rounded bg-[#141c30] hover:bg-[#1e2a45] border border-[#243252] text-slate-200 flex items-center gap-1"
                >
                  <RefreshCw className="w-3 h-3" />
                  <span>Health Check</span>
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      {storageTargets.length > 0 && (
        <div className="space-y-3 pt-2">
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-300 flex items-center gap-2">
            <Database className="w-4 h-4 text-sky-400" />
            <span>Active Storage Targets ({storageTargets.length})</span>
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {storageTargets.map((st) => (
              <div
                key={st.target}
                className="bg-[#0d1322] border border-[#1d2842] rounded-xl p-4 flex flex-col gap-2"
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-bold text-white">{st.target}</span>
                  <span className="px-2 py-0.5 rounded bg-sky-500/15 border border-sky-500/30 text-sky-300 text-[11px] font-mono">
                    {st.backend}
                  </span>
                </div>
                <div className="text-xs text-slate-400">
                  {st.indexed_vectors !== undefined && `Indexed vectors: ${st.indexed_vectors}`}
                  {st.stored_objects !== undefined && `Stored objects: ${st.stored_objects}`}
                  {st.local_documents !== undefined && `Stored telemetry docs: ${st.local_documents}`}
                  {st.local_kv_keys !== undefined && `Active KV keys: ${st.local_kv_keys}`}
                  {st.neo4j_connected !== undefined && (st.neo4j_connected ? "Neo4j Bolt live" : "NetworkX property graph active")}
                  {st.details && st.details}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
