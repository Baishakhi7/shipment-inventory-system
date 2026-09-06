import { useEffect, useState } from "react";
import axios from "axios";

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
];

function Shipments() {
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

  useEffect(() => {
    fetchShipments();
  }, []);

  const fetchShipments = async () => {
    try {
      const response = await axios.get(
        "http://localhost:8000/shipments/"
      );

      setShipments(response.data);
    } catch (error) {
      setError("Unable to load shipments.");
    } finally {
      setLoading(false);
    }
  };

  const createShipment = async () => {
    if (
      !customerName.trim() ||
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

      await axios.post(
        "http://localhost:8000/shipments/",
        {
          customer_name: customerName,
          origin: origin,
          destination: destination,
          sku: sku,
          quantity: Number(quantity),
        }
      );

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

  const updateStatus = async (
    shipmentId: number,
    newStatus: string
  ) => {
    try {
      setError("");
      setSuccess("");

      await axios.patch(
        `http://localhost:8000/shipments/${shipmentId}/status`,
        {
          status: newStatus,
        }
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
      <div className="page-header">
        <div>
          <h1>Shipments</h1>
          <p>Manage and track all shipments</p>
        </div>

        <button
          onClick={() => {
            setShowForm(!showForm);
            setError("");
            setSuccess("");
          }}
          style={{
            marginTop: "20px",
            padding: "12px 20px",
            background: "#4338ca",
            color: "white",
            border: "none",
            borderRadius: "8px",
            fontWeight: "600",
            cursor: "pointer",
          }}
        >
          {showForm ? "Cancel" : "+ Create Shipment"}
        </button>
      </div>

      {error && (
        <p
          style={{
            color: "#dc2626",
            marginBottom: "16px",
          }}
        >
          {error}
        </p>
      )}

      {success && (
        <p
          style={{
            color: "#166534",
            marginBottom: "16px",
          }}
        >
          {success}
        </p>
      )}

      {showForm && (
        <div
          className="recent-section"
          style={{ marginBottom: "24px" }}
        >
          <h2>Create Shipment</h2>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              gap: "16px",
              marginTop: "20px",
            }}
          >
            <input
              type="text"
              placeholder="Customer Name"
              value={customerName}
              onChange={(e) => setCustomerName(e.target.value)}
              style={inputStyle}
            />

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
            style={{
              marginTop: "20px",
              padding: "12px 24px",
              background: "#16a34a",
              color: "white",
              border: "none",
              borderRadius: "8px",
              fontWeight: "600",
              cursor: "pointer",
            }}
          >
            {creating ? "Creating..." : "Create Shipment"}
          </button>
        </div>
      )}

      <div className="recent-section">
        <h2>All Shipments</h2>

        {shipments.length === 0 ? (
          <p>No shipments found.</p>
        ) : (
          <div className="shipment-list">
            {shipments.map((shipment) => (
              <div
                className="shipment-row"
                key={shipment.id}
                style={{
                  gridTemplateColumns:
                    "1.2fr 1fr 1.5fr 1.5fr",
                }}
              >
                <span>{shipment.tracking_number}</span>

                <span>{shipment.customer_name}</span>

                <span>
                  {shipment.origin} → {shipment.destination}
                </span>

                <select
                  value={shipment.status}
                  onChange={(e) =>
                    updateStatus(
                      shipment.id,
                      e.target.value
                    )
                  }
                  style={{
                    padding: "8px",
                    border: "1px solid #d1d5db",
                    borderRadius: "8px",
                    fontWeight: "600",
                    background: "white",
                    cursor: "pointer",
                  }}
                >
                  {STATUS_OPTIONS.map((status) => (
                    <option key={status} value={status}>
                      {status}
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

const inputStyle = {
  padding: "12px",
  border: "1px solid #d1d5db",
  borderRadius: "8px",
  fontSize: "16px",
  width: "100%",
};

export default Shipments;