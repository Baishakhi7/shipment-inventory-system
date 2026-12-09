import { useEffect, useState } from "react";
import { shipmentApi } from "../api";
import { isStaff, useAuth } from "../auth";

interface Shipment {
  id: number;
  tracking_number: string;
  customer_name: string;
  origin: string;
  destination: string;
  status: string;
  created_at: string;
  updated_at: string | null;
}

const STATUS_OPTIONS = [
  "CREATED",
  "PICKED_UP",
  "IN_TRANSIT",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
  "CANCELLED",
];

// Customers may cancel only before the parcel is on the road
const CANCELLABLE = ["CREATED", "PICKED_UP"];

function Shipments() {
  const { user } = useAuth();
  const staff = isStaff(user);

  const [shipments, setShipments] = useState<Shipment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [showForm, setShowForm] = useState(false);
  const [creating, setCreating] = useState(false);

  const [customerName, setCustomerName] = useState("");
  const [origin, setOrigin] = useState("");
  const [destination, setDestination] = useState("");
  const [sku, setSku] = useState("");
  const [quantity, setQuantity] = useState("");

  // Edit shipment state
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editCustomerName, setEditCustomerName] = useState("");
  const [editOrigin, setEditOrigin] = useState("");
  const [editDestination, setEditDestination] = useState("");
  const [updating, setUpdating] = useState(false);

  useEffect(() => {
    fetchShipments();
  }, []);

  const fetchShipments = async () => {
    try {
      setError("");

      const response = await shipmentApi.get("/shipments/");

      setShipments(response.data);
    } catch (error) {
      setError("Unable to load shipments.");
    } finally {
      setLoading(false);
    }
  };

  const createShipment = async () => {
    if (
      (staff && !customerName.trim()) ||
      !origin.trim() ||
      !destination.trim() ||
      !sku.trim() ||
      !quantity
    ) {
      setError("Please fill in all fields.");
      return;
    }

    try {
      setCreating(true);
      setError("");
      setSuccess("");

      await shipmentApi.post("/shipments/", {
        // For customers the backend uses the name from their login
        customer_name: staff ? customerName.trim() : user?.name ?? "",
        origin: origin.trim(),
        destination: destination.trim(),
        sku: sku.trim(),
        quantity: Number(quantity),
      });

      setSuccess("Shipment created successfully!");

      setCustomerName("");
      setOrigin("");
      setDestination("");
      setSku("");
      setQuantity("");

      setShowForm(false);

      await fetchShipments();
    } catch (error: any) {
      if (error.response?.data?.detail) {
        setError(error.response.data.detail);
      } else {
        setError("Unable to create shipment.");
      }
    } finally {
      setCreating(false);
    }
  };

  const startEditing = (shipment: Shipment) => {
    setEditingId(shipment.id);

    setEditCustomerName(shipment.customer_name);
    setEditOrigin(shipment.origin);
    setEditDestination(shipment.destination);

    setError("");
    setSuccess("");
  };

  const cancelEditing = () => {
    setEditingId(null);

    setEditCustomerName("");
    setEditOrigin("");
    setEditDestination("");
  };

  const updateShipment = async (shipmentId: number) => {
    if (
      !editCustomerName.trim() ||
      !editOrigin.trim() ||
      !editDestination.trim()
    ) {
      setError("Please fill in all fields.");
      return;
    }

    try {
      setUpdating(true);
      setError("");
      setSuccess("");

      await shipmentApi.put(`/shipments/${shipmentId}`, {
        customer_name: editCustomerName.trim(),
        origin: editOrigin.trim(),
        destination: editDestination.trim(),
      });

      setSuccess("Shipment updated successfully!");

      cancelEditing();

      await fetchShipments();
    } catch (error: any) {
      if (error.response?.data?.detail) {
        setError(error.response.data.detail);
      } else {
        setError("Unable to update shipment.");
      }
    } finally {
      setUpdating(false);
    }
  };

  const updateStatus = async (shipmentId: number, newStatus: string) => {
    try {
      setError("");
      setSuccess("");

      await shipmentApi.patch(
        `/shipments/${shipmentId}/status`,
        {
          status: newStatus,
        },
      );

      setSuccess("Shipment status updated successfully!");

      await fetchShipments();
    } catch (error: any) {
      if (error.response?.data?.detail) {
        setError(error.response.data.detail);
      } else {
        setError("Unable to update shipment status.");
      }
    }
  };

  if (loading) {
    return <p>Loading shipments...</p>;
  }

  return (
    <div className="dashboard">
      {/* PAGE HEADER */}
      <div className="page-header">
        <div>
          <h1>{staff ? "Shipments" : "My Shipments"}</h1>
          <p>{staff ? "Manage and track all shipments" : "Your orders and their delivery status"}</p>
        </div>

        <button
          onClick={() => {
            setShowForm(!showForm);
            setError("");
            setSuccess("");
          }}
          style={headerButton}
        >
          {showForm ? "Cancel" : "+ Create Shipment"}
        </button>
      </div>

      {/* MESSAGES */}

      {error && <p style={errorStyle}>{error}</p>}

      {success && <p style={successStyle}>{success}</p>}

      {/* CREATE SHIPMENT */}

      {showForm && (
        <div className="recent-section" style={{ marginBottom: "24px" }}>
          <h2>Create Shipment</h2>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              gap: "16px",
              marginTop: "20px",
            }}
          >
            {staff && (
              <input
                type="text"
                placeholder="Customer Name"
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
                style={inputStyle}
              />
            )}

            <input
              type="text"
              placeholder="Origin"
              value={origin}
              onChange={(e) => setOrigin(e.target.value)}
              style={inputStyle}
            />

            <input
              type="text"
              placeholder="Destination"
              value={destination}
              onChange={(e) => setDestination(e.target.value)}
              style={inputStyle}
            />

            <input
              type="text"
              placeholder="SKU (e.g. LAP-001)"
              value={sku}
              onChange={(e) => setSku(e.target.value)}
              style={inputStyle}
            />

            <input
              type="number"
              placeholder="Quantity"
              min="1"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              style={inputStyle}
            />
          </div>

          <button
            onClick={createShipment}
            disabled={creating}
            style={createButton}
          >
            {creating ? "Creating..." : "Create Shipment"}
          </button>
        </div>
      )}

      {/* SHIPMENT LIST */}

      <div className="recent-section">
        <h2>All Shipments</h2>

        {shipments.length === 0 ? (
          <p>No shipments found.</p>
        ) : (
          <div className="shipment-list">
            {shipments.map((shipment) => (
              <div key={shipment.id}>
                {/* NORMAL SHIPMENT ROW */}

                {editingId !== shipment.id && (
                  <div
                    className="shipment-row"
                    style={{
                      gridTemplateColumns: "1.2fr 1fr 1.5fr 1.5fr 0.8fr",
                    }}
                  >
                    <span>{shipment.tracking_number}</span>

                    <span>{shipment.customer_name}</span>

                    <span>
                      {shipment.origin} → {shipment.destination}
                    </span>

                    {staff ? (
                      <select
                        value={shipment.status}
                        onChange={(e) =>
                          updateStatus(shipment.id, e.target.value)
                        }
                        style={statusSelect}
                      >
                        {STATUS_OPTIONS.map((status) => (
                          <option key={status} value={status}>
                            {status}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <span className="status created">{shipment.status}</span>
                    )}

                    {staff ? (
                      <button
                        onClick={() => startEditing(shipment)}
                        style={editButton}
                      >
                        Edit
                      </button>
                    ) : CANCELLABLE.includes(shipment.status) ? (
                      <button
                        onClick={() => {
                          if (window.confirm(`Cancel shipment ${shipment.tracking_number}?`)) {
                            updateStatus(shipment.id, "CANCELLED");
                          }
                        }}
                        style={{ ...editButton, background: "#dc2626", color: "white" }}
                      >
                        Cancel
                      </button>
                    ) : (
                      <span />
                    )}
                  </div>
                )}

                {/* EDIT FORM */}

                {editingId === shipment.id && (
                  <div
                    style={{
                      padding: "20px",
                      background: "#f8fafc",
                      borderBottom: "1px solid #e5e7eb",
                    }}
                  >
                    <div
                      style={{
                        display: "grid",
                        gridTemplateColumns: "1fr 1fr 1fr",
                        gap: "14px",
                      }}
                    >
                      <div>
                        <label style={labelStyle}>Customer Name</label>

                        <input
                          type="text"
                          value={editCustomerName}
                          onChange={(e) => setEditCustomerName(e.target.value)}
                          style={inputStyle}
                        />
                      </div>

                      <div>
                        <label style={labelStyle}>Origin</label>

                        <input
                          type="text"
                          value={editOrigin}
                          onChange={(e) => setEditOrigin(e.target.value)}
                          style={inputStyle}
                        />
                      </div>

                      <div>
                        <label style={labelStyle}>Destination</label>

                        <input
                          type="text"
                          value={editDestination}
                          onChange={(e) => setEditDestination(e.target.value)}
                          style={inputStyle}
                        />
                      </div>
                    </div>

                    <div
                      style={{
                        display: "flex",
                        gap: "10px",
                        marginTop: "16px",
                      }}
                    >
                      <button
                        onClick={() => updateShipment(shipment.id)}
                        disabled={updating}
                        style={saveButton}
                      >
                        {updating ? "Saving..." : "Save Changes"}
                      </button>

                      <button onClick={cancelEditing} style={cancelButton}>
                        Cancel
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/* ---------------- STYLES ---------------- */

const headerButton: React.CSSProperties = {
  marginTop: "20px",
  padding: "12px 20px",
  background: "#4338ca",
  color: "white",
  border: "none",
  borderRadius: "8px",
  fontWeight: 600,
  cursor: "pointer",
};

const createButton: React.CSSProperties = {
  marginTop: "20px",
  padding: "12px 24px",
  background: "#16a34a",
  color: "white",
  border: "none",
  borderRadius: "8px",
  fontWeight: 600,
  cursor: "pointer",
};

const editButton: React.CSSProperties = {
  padding: "8px 14px",
  background: "#eef2ff",
  color: "#4338ca",
  border: "1px solid #c7d2fe",
  borderRadius: "7px",
  fontWeight: 600,
  cursor: "pointer",
};

const saveButton: React.CSSProperties = {
  padding: "9px 16px",
  background: "#16a34a",
  color: "white",
  border: "none",
  borderRadius: "7px",
  fontWeight: 600,
  cursor: "pointer",
};

const cancelButton: React.CSSProperties = {
  padding: "9px 16px",
  background: "white",
  color: "#475569",
  border: "1px solid #cbd5e1",
  borderRadius: "7px",
  fontWeight: 600,
  cursor: "pointer",
};

const statusSelect: React.CSSProperties = {
  padding: "8px",
  border: "1px solid #d1d5db",
  borderRadius: "8px",
  fontWeight: 600,
  background: "white",
  cursor: "pointer",
};

const inputStyle: React.CSSProperties = {
  padding: "12px",
  border: "1px solid #d1d5db",
  borderRadius: "8px",
  fontSize: "15px",
  width: "100%",
  boxSizing: "border-box",
};

const labelStyle: React.CSSProperties = {
  display: "block",
  marginBottom: "6px",
  fontSize: "13px",
  fontWeight: 600,
  color: "#475569",
};

const errorStyle: React.CSSProperties = {
  color: "#dc2626",
  background: "#fef2f2",
  padding: "10px 14px",
  borderRadius: "8px",
  marginBottom: "16px",
};

const successStyle: React.CSSProperties = {
  color: "#166534",
  background: "#f0fdf4",
  padding: "10px 14px",
  borderRadius: "8px",
  marginBottom: "16px",
};

export default Shipments;
