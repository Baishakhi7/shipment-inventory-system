import { useEffect, useState } from "react";
import { errorMessage, inventoryApi } from "../api";
import { useAuth } from "../auth";

// One row = one product in one warehouse
interface InventoryItem {
  id: number;
  sku: string;
  product_name: string;
  warehouse_code: string;
  warehouse_city: string;
  quantity: number;
  reserved_quantity: number;
}

interface Warehouse {
  id: number;
  code: string;
  name: string;
  city: string;
}

function Inventory() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [warehouseFilter, setWarehouseFilter] = useState("");
  const [warehouseCode, setWarehouseCode] = useState("");

  const [showWarehouseForm, setShowWarehouseForm] = useState(false);
  const [newCode, setNewCode] = useState("");
  const [newName, setNewName] = useState("");
  const [newCity, setNewCity] = useState("");
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [showAddForm, setShowAddForm] = useState(false);

  const [sku, setSku] = useState("");
  const [productName, setProductName] = useState("");
  const [quantity, setQuantity] = useState("");

  const [stockItemId, setStockItemId] = useState<number | null>(null);
  const [stockQuantity, setStockQuantity] = useState("");

  const fetchInventory = async () => {
    try {
      setError("");

      const [stockResponse, warehouseResponse] = await Promise.all([
        inventoryApi.get("/inventory/", {
          params: { warehouse: warehouseFilter || undefined },
        }),
        inventoryApi.get("/warehouses/"),
      ]);

      setItems(stockResponse.data);
      setWarehouses(warehouseResponse.data);
    } catch (error) {
      setError("Unable to load inventory.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchInventory();
  }, [warehouseFilter]);

  const handleAddWarehouse = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setError("");
      await inventoryApi.post("/warehouses/", {
        code: newCode.trim(),
        name: newName.trim(),
        city: newCity.trim(),
      });
      setNewCode("");
      setNewName("");
      setNewCity("");
      setShowWarehouseForm(false);
      await fetchInventory();
    } catch (error) {
      setError(errorMessage(error, "Unable to add warehouse."));
    }
  };

  const handleAddInventory = async (e: React.FormEvent) => {
    e.preventDefault();

    try {
      setError("");

      await inventoryApi.post("/inventory/", {
        sku: sku.trim(),
        product_name: productName.trim(),
        warehouse_code: warehouseCode || warehouses[0]?.code || "",
        quantity: Number(quantity),
      });

      setSku("");
      setProductName("");
      setQuantity("");
      setShowAddForm(false);

      await fetchInventory();
    } catch (error: any) {
      setError(
        error.response?.data?.detail ||
          "Unable to add inventory item."
      );
    }
  };

  const handleAddStock = async (
    e: React.FormEvent,
    itemId: number
  ) => {
    e.preventDefault();

    try {
      setError("");

      await inventoryApi.patch(
        `/inventory/${itemId}/add-stock`,
        {
          quantity: Number(stockQuantity),
        }
      );

      setStockItemId(null);
      setStockQuantity("");

      await fetchInventory();
    } catch (error: any) {
      setError(
        error.response?.data?.detail ||
          "Unable to add stock."
      );
    }
  };

  if (loading) {
    return (
      <div className="dashboard">
        <p>Loading inventory...</p>
      </div>
    );
  }

  return (
    <div className="dashboard">

      {/* PAGE HEADER */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-end",
          marginBottom: "28px",
        }}
      >
        <div className="page-header" style={{ marginBottom: 0 }}>
          <h1>Inventory</h1>
          <p>Manage product stock and availability</p>
        </div>

        {/* Only admins can add products / warehouses (the API enforces it too) */}
        {isAdmin && (
          <div style={{ display: "flex", gap: "10px" }}>
            <button
              onClick={() => {
                setShowWarehouseForm(!showWarehouseForm);
                setError("");
              }}
              style={{ ...addInventoryButton, background: "white", color: "#4338ca", border: "1px solid #c7d2fe" }}
            >
              {showWarehouseForm ? "Cancel" : "+ Add Warehouse"}
            </button>
            <button
              onClick={() => {
                setShowAddForm(!showAddForm);
                setError("");
              }}
              style={addInventoryButton}
            >
              {showAddForm ? "Cancel" : "+ Add Inventory"}
            </button>
          </div>
        )}
      </div>

      {/* ERROR */}
      {error && (
        <div
          style={{
            background: "#fef2f2",
            color: "#dc2626",
            border: "1px solid #fecaca",
            padding: "12px 16px",
            borderRadius: "8px",
            marginBottom: "20px",
          }}
        >
          {error}
        </div>
      )}

      {/* ADD WAREHOUSE FORM */}
      {showWarehouseForm && (
        <div style={formCard}>
          <h2 style={{ marginTop: 0, marginBottom: "20px" }}>Add Warehouse</h2>
          <form onSubmit={handleAddWarehouse}>
            <div style={{ display: "grid", gridTemplateColumns: "0.6fr 1.5fr 1fr", gap: "18px" }}>
              <div>
                <label style={labelStyle}>Code</label>
                <input placeholder="PUN" value={newCode} onChange={(e) => setNewCode(e.target.value)} required style={inputStyle} />
              </div>
              <div>
                <label style={labelStyle}>Name</label>
                <input placeholder="Pune Hub" value={newName} onChange={(e) => setNewName(e.target.value)} required style={inputStyle} />
              </div>
              <div>
                <label style={labelStyle}>City</label>
                <input placeholder="Pune" value={newCity} onChange={(e) => setNewCity(e.target.value)} required style={inputStyle} />
              </div>
            </div>
            <div style={{ marginTop: "20px" }}>
              <button type="submit" style={primaryButton}>Add Warehouse</button>
            </div>
          </form>
        </div>
      )}

      {/* WAREHOUSE FILTER */}
      <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", marginBottom: "20px" }}>
        {[{ code: "", city: "All warehouses" }, ...warehouses].map((w) => (
          <button
            key={w.code || "all"}
            onClick={() => setWarehouseFilter(w.code)}
            style={{
              padding: "8px 14px",
              borderRadius: "20px",
              border: "1px solid #c7d2fe",
              background: warehouseFilter === w.code ? "#4338ca" : "white",
              color: warehouseFilter === w.code ? "white" : "#4338ca",
              fontWeight: 600,
              cursor: "pointer",
            }}
          >
            {w.code ? `${w.code} · ${w.city}` : w.city}
          </button>
        ))}
      </div>

      {/* ADD INVENTORY FORM */}
      {showAddForm && (
        <div style={formCard}>
          <h2 style={{ marginTop: 0, marginBottom: "20px" }}>
            Add New Inventory
          </h2>

          <form onSubmit={handleAddInventory}>
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 1.5fr 1fr 1fr",
                gap: "18px",
              }}
            >
              <div>
                <label style={labelStyle}>SKU</label>

                <input
                  type="text"
                  placeholder="LAP-005"
                  value={sku}
                  onChange={(e) => setSku(e.target.value)}
                  required
                  style={inputStyle}
                />
              </div>

              <div>
                <label style={labelStyle}>Product Name</label>

                <input
                  type="text"
                  placeholder="HP Laptop"
                  value={productName}
                  onChange={(e) =>
                    setProductName(e.target.value)
                  }
                  required
                  style={inputStyle}
                />
              </div>

              <div>
                <label style={labelStyle}>Warehouse</label>
                <select
                  value={warehouseCode || warehouses[0]?.code || ""}
                  onChange={(e) => setWarehouseCode(e.target.value)}
                  required
                  style={inputStyle}
                >
                  {warehouses.length === 0 && <option value="">Add a warehouse first</option>}
                  {warehouses.map((w) => (
                    <option key={w.code} value={w.code}>
                      {w.code} · {w.city}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label style={labelStyle}>Quantity</label>

                <input
                  type="number"
                  min="1"
                  placeholder="50"
                  value={quantity}
                  onChange={(e) =>
                    setQuantity(e.target.value)
                  }
                  required
                  style={inputStyle}
                />
              </div>
            </div>

            <div style={{ marginTop: "20px" }}>
              <button
                type="submit"
                style={primaryButton}
              >
                Add Inventory
              </button>
            </div>
          </form>
        </div>
      )}

      {/* INVENTORY TABLE */}
      <div style={tableCard}>
        <div
          style={{
            padding: "22px 24px",
            borderBottom: "1px solid #e5e7eb",
          }}
        >
          <h2 style={{ margin: 0 }}>
            Inventory Items
          </h2>

          <p
            style={{
              margin: "6px 0 0",
              color: "#64748b",
              fontSize: "14px",
            }}
          >
            {items.length} stock {items.length === 1 ? "line" : "lines"}
            {warehouseFilter ? ` in ${warehouseFilter}` : " across all warehouses"}
          </p>
        </div>

        {items.length === 0 ? (
          <div
            style={{
              padding: "40px",
              textAlign: "center",
              color: "#64748b",
            }}
          >
            No inventory items found.
          </div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            {/* TABLE HEADER */}
            <div style={tableHeader}>
              <span>SKU</span>
              <span>PRODUCT</span>
              <span>AVAILABLE</span>
              <span>RESERVED</span>
              <span>TOTAL</span>
              <span>ACTION</span>
            </div>

            {/* TABLE ROWS */}
            {items.map((item) => {
              const available =
                item.quantity -
                item.reserved_quantity;

              return (
                <div key={item.id}>
                  <div style={tableRow}>

                    {/* SKU */}
                    <span
                      style={{
                        fontWeight: 600,
                        color: "#1e3a8a",
                      }}
                    >
                      {item.sku}
                    </span>

                    {/* PRODUCT */}
                    <span
                      style={{
                        fontWeight: 500,
                      }}
                    >
                      {item.product_name}
                      <div style={{ fontSize: "12px", color: "#64748b", fontWeight: 400, marginTop: "3px" }}>
                        {item.warehouse_code} · {item.warehouse_city}
                      </div>
                    </span>

                    {/* AVAILABLE */}
                    <span>
                      <span
                        style={{
                          ...stockBadge,
                          background:
                            available > 0
                              ? "#dcfce7"
                              : "#fee2e2",
                          color:
                            available > 0
                              ? "#166534"
                              : "#991b1b",
                        }}
                      >
                        {available}
                      </span>
                    </span>

                    {/* RESERVED */}
                    <span
                      style={{
                        color: "#64748b",
                      }}
                    >
                      {item.reserved_quantity}
                    </span>

                    {/* TOTAL */}
                    <span
                      style={{
                        fontWeight: 600,
                      }}
                    >
                      {item.quantity}
                    </span>

                    {/* ACTION */}
                    <span>
                      <button
                        onClick={() => {
                          setStockItemId(
                            stockItemId === item.id
                              ? null
                              : item.id
                          );
                          setStockQuantity("");
                          setError("");
                        }}
                        style={stockButton}
                      >
                        {stockItemId === item.id
                          ? "Cancel"
                          : "+ Add Stock"}
                      </button>
                    </span>
                  </div>

                  {/* ADD STOCK FORM */}
                  {stockItemId === item.id && (
                    <form
                      onSubmit={(e) =>
                        handleAddStock(
                          e,
                          item.id
                        )
                      }
                      style={{
                        display: "flex",
                        justifyContent: "flex-end",
                        alignItems: "center",
                        gap: "10px",
                        padding:
                          "14px 24px",
                        background:
                          "#f8fafc",
                        borderBottom:
                          "1px solid #e5e7eb",
                      }}
                    >
                      <span
                        style={{
                          fontSize: "14px",
                          color: "#475569",
                        }}
                      >
                        Add stock for{" "}
                        <strong>
                          {item.sku}
                        </strong>
                      </span>

                      <input
                        type="number"
                        min="1"
                        placeholder="Quantity"
                        value={stockQuantity}
                        onChange={(e) =>
                          setStockQuantity(
                            e.target.value
                          )
                        }
                        required
                        style={{
                          ...inputStyle,
                          width: "120px",
                        }}
                      />

                      <button
                        type="submit"
                        style={primaryButton}
                      >
                        Add Stock
                      </button>
                    </form>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

/* ---------------- STYLES ---------------- */

const addInventoryButton: React.CSSProperties = {
  padding: "11px 18px",
  border: "none",
  borderRadius: "8px",
  background: "#4338ca",
  color: "white",
  fontSize: "14px",
  fontWeight: 600,
  cursor: "pointer",
};

const formCard: React.CSSProperties = {
  background: "white",
  border: "1px solid #e2e8f0",
  borderRadius: "12px",
  padding: "24px",
  marginBottom: "24px",
  boxShadow: "0 1px 3px rgba(0,0,0,0.04)",
};

const tableCard: React.CSSProperties = {
  background: "white",
  border: "1px solid #e2e8f0",
  borderRadius: "12px",
  overflow: "hidden",
  boxShadow: "0 1px 3px rgba(0,0,0,0.04)",
};

const tableHeader: React.CSSProperties = {
  display: "grid",
  gridTemplateColumns:
    "1.1fr 2fr 1.2fr 1.1fr 1fr 1.3fr",
  padding: "14px 24px",
  background: "#f8fafc",
  color: "#64748b",
  fontSize: "12px",
  fontWeight: 700,
  letterSpacing: "0.04em",
};

const tableRow: React.CSSProperties = {
  display: "grid",
  gridTemplateColumns:
    "1.1fr 2fr 1.2fr 1.1fr 1fr 1.3fr",
  alignItems: "center",
  padding: "20px 24px",
  borderBottom: "1px solid #e5e7eb",
  color: "#0f172a",
  fontSize: "14px",
};

const stockBadge: React.CSSProperties = {
  display: "inline-block",
  minWidth: "42px",
  padding: "5px 9px",
  borderRadius: "6px",
  textAlign: "center",
  fontWeight: 600,
  fontSize: "13px",
};

const stockButton: React.CSSProperties = {
  padding: "8px 13px",
  border: "1px solid #c7d2fe",
  borderRadius: "7px",
  background: "#eef2ff",
  color: "#4338ca",
  fontSize: "13px",
  fontWeight: 600,
  cursor: "pointer",
};

const primaryButton: React.CSSProperties = {
  padding: "10px 18px",
  border: "none",
  borderRadius: "7px",
  background: "#4338ca",
  color: "white",
  fontSize: "14px",
  fontWeight: 600,
  cursor: "pointer",
};

const labelStyle: React.CSSProperties = {
  display: "block",
  fontSize: "13px",
  fontWeight: 600,
  color: "#334155",
  marginBottom: "7px",
};

const inputStyle: React.CSSProperties = {
  width: "100%",
  padding: "10px 12px",
  border: "1px solid #cbd5e1",
  borderRadius: "7px",
  fontSize: "14px",
  boxSizing: "border-box",
  outline: "none",
};

export default Inventory;