import { useEffect, useState } from "react";

import { errorMessage, inventoryApi, shipmentApi } from "../api";

// Shape of GET /analytics/summary (Shipment Service)
interface Summary {
  total_shipments: number;
  delivered: number;
  cancelled: number;
  in_progress: number;
  cancellation_rate: number;
  avg_delivery_hours: number | null;
  by_status: Record<string, number>;
  per_day: { date: string; count: number }[];
  top_products: { sku: string; name: string; units: number }[];
  top_destinations: { destination: string; count: number }[];
}

interface LowStockItem {
  id: number;
  sku: string;
  product_name: string;
  warehouse_code: string;
  available: number;
}

interface Shipment {
  id: number;
  tracking_number: string;
  customer_name: string;
  origin: string;
  destination: string;
  status: string;
  created_at: string;
}

const STATUS_ORDER = ["CREATED", "PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"];

const STATUS_COLOURS: Record<string, string> = {
  CREATED: "#93c5fd",
  PICKED_UP: "#a5b4fc",
  IN_TRANSIT: "#fcd34d",
  OUT_FOR_DELIVERY: "#fdba74",
  DELIVERED: "#86efac",
  CANCELLED: "#fca5a5",
};

function formatHours(hours: number | null): string {
  if (hours === null) return "–";
  if (hours < 1) return `${Math.round(hours * 60)} min`;
  if (hours < 48) return `${hours.toFixed(1)} h`;
  return `${(hours / 24).toFixed(1)} days`;
}

function Dashboard() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [lowStock, setLowStock] = useState<LowStockItem[]>([]);
  const [recent, setRecent] = useState<Shipment[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      try {
        const [summaryResponse, lowStockResponse, shipmentsResponse] = await Promise.all([
          shipmentApi.get("/analytics/summary"),
          inventoryApi.get("/inventory/low-stock", { params: { threshold: 5 } }),
          shipmentApi.get("/shipments/"),
        ]);
        setSummary(summaryResponse.data);
        setLowStock(lowStockResponse.data);
        setRecent(shipmentsResponse.data.slice(0, 5));
      } catch (err) {
        setError(errorMessage(err, "Unable to load dashboard."));
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  if (loading) {
    return (
      <div className="dashboard">
        <p>Loading dashboard...</p>
      </div>
    );
  }

  if (!summary) {
    return (
      <div className="dashboard">
        <p style={{ color: "#dc2626" }}>{error}</p>
      </div>
    );
  }

  const busiestDay = Math.max(1, ...summary.per_day.map((d) => d.count));
  const topUnits = Math.max(1, ...summary.top_products.map((p) => p.units));

  return (
    <div className="dashboard">
      <div className="page-header">
        <h1>Dashboard</h1>
        <p>Overview of your logistics operations</p>
      </div>

      {/* KEY NUMBERS */}
      <div className="stats-grid">
        <div className="stat-card">
          <span>Total Shipments</span>
          <h2>{summary.total_shipments}</h2>
        </div>
        <div className="stat-card">
          <span>In Progress</span>
          <h2>{summary.in_progress}</h2>
        </div>
        <div className="stat-card">
          <span>Avg. Delivery Time</span>
          <h2>{formatHours(summary.avg_delivery_hours)}</h2>
        </div>
        <div className="stat-card">
          <span>Cancellation Rate</span>
          <h2>{summary.cancellation_rate}%</h2>
        </div>
      </div>

      <div style={twoColumns}>
        {/* ORDERS PER DAY */}
        <div className="recent-section">
          <h2>Orders, last 14 days</h2>
          <div style={{ display: "flex", alignItems: "flex-end", gap: "6px", height: "160px" }}>
            {summary.per_day.map((d) => (
              <div key={d.date} style={{ flex: 1, textAlign: "center" }} title={`${d.date}: ${d.count}`}>
                <div style={{ fontSize: "11px", color: "#6b7280", marginBottom: "4px" }}>
                  {d.count || ""}
                </div>
                <div
                  style={{
                    height: `${(d.count / busiestDay) * 120}px`,
                    minHeight: d.count ? "4px" : "1px",
                    background: d.count ? "#4338ca" : "#e5e7eb",
                    borderRadius: "4px 4px 0 0",
                  }}
                />
                <div style={{ fontSize: "10px", color: "#9ca3af", marginTop: "4px" }}>
                  {d.date.slice(8)}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* STATUS BREAKDOWN */}
        <div className="recent-section">
          <h2>By status</h2>
          {summary.total_shipments === 0 ? (
            <p style={{ color: "#6b7280" }}>No shipments yet.</p>
          ) : (
            <>
              <div style={{ display: "flex", height: "18px", borderRadius: "9px", overflow: "hidden", marginBottom: "16px" }}>
                {STATUS_ORDER.filter((s) => summary.by_status[s]).map((s) => (
                  <div
                    key={s}
                    title={`${s}: ${summary.by_status[s]}`}
                    style={{ flex: summary.by_status[s], background: STATUS_COLOURS[s] }}
                  />
                ))}
              </div>
              {STATUS_ORDER.filter((s) => summary.by_status[s]).map((s) => (
                <div key={s} style={legendRow}>
                  <span>
                    <span style={{ ...dot, background: STATUS_COLOURS[s] }} />
                    {s.replaceAll("_", " ")}
                  </span>
                  <strong>{summary.by_status[s]}</strong>
                </div>
              ))}
            </>
          )}
        </div>
      </div>

      <div style={twoColumns}>
        {/* TOP PRODUCTS */}
        <div className="recent-section">
          <h2>Best-selling products</h2>
          {summary.top_products.length === 0 && <p style={{ color: "#6b7280" }}>No orders yet.</p>}
          {summary.top_products.map((p) => (
            <div key={p.sku} style={{ marginBottom: "12px" }}>
              <div style={legendRow}>
                <span>{p.name}</span>
                <strong>{p.units} units</strong>
              </div>
              <div style={{ height: "8px", background: "#eef2ff", borderRadius: "4px" }}>
                <div style={{ width: `${(p.units / topUnits) * 100}%`, height: "100%", background: "#6366f1", borderRadius: "4px" }} />
              </div>
            </div>
          ))}
        </div>

        {/* LOW STOCK */}
        <div className="recent-section">
          <h2>Low stock (5 or fewer free)</h2>
          {lowStock.length === 0 ? (
            <p style={{ color: "#166534" }}>All products are well stocked.</p>
          ) : (
            lowStock.map((item) => (
              <div key={item.id} style={legendRow}>
                <span>
                  {item.product_name}
                  <span style={{ color: "#6b7280", fontSize: "12px" }}> · {item.warehouse_code}</span>
                </span>
                <strong style={{ color: item.available === 0 ? "#dc2626" : "#b45309" }}>
                  {item.available} left
                </strong>
              </div>
            ))
          )}
        </div>
      </div>

      {/* RECENT SHIPMENTS */}
      <div className="recent-section">
        <h2>Recent Shipments</h2>
        {recent.length === 0 ? (
          <p>No shipments yet.</p>
        ) : (
          <div className="shipment-list">
            {recent.map((shipment) => (
              <div key={shipment.id} className="shipment-row">
                <span>{shipment.tracking_number}</span>
                <span>{shipment.customer_name}</span>
                <span>
                  {shipment.origin} → {shipment.destination}
                </span>
                <span
                  className="status"
                  style={{ background: STATUS_COLOURS[shipment.status] ?? "#e5e7eb" }}
                >
                  {shipment.status}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

const twoColumns: React.CSSProperties = {
  display: "grid",
  gridTemplateColumns: "1.4fr 1fr",
  gap: "20px",
  marginBottom: "20px",
};

const legendRow: React.CSSProperties = {
  display: "flex",
  justifyContent: "space-between",
  padding: "6px 0",
  fontSize: "14px",
};

const dot: React.CSSProperties = {
  display: "inline-block",
  width: "10px",
  height: "10px",
  borderRadius: "50%",
  marginRight: "8px",
};

export default Dashboard;
