import { useState } from "react";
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

function TrackShipment() {
  const [trackingNumber, setTrackingNumber] = useState("");
  const [shipment, setShipment] = useState<Shipment | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const trackShipment = async () => {
    if (!trackingNumber.trim()) {
      setError("Please enter a tracking number.");
      return;
    }

    try {
      setLoading(true);
      setError("");
      setShipment(null);

      // Get all shipments from the backend
      const response = await axios.get(
        "http://localhost:8000/shipments/"
      );

      // Find the shipment matching the entered tracking number
      const foundShipment = response.data.find(
        (item: Shipment) =>
          item.tracking_number.toLowerCase() ===
          trackingNumber.trim().toLowerCase()
      );

      if (!foundShipment) {
        setError("Shipment not found.");
        return;
      }

      setShipment(foundShipment);
    } catch (error) {
      setError("Unable to connect to shipment service.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="dashboard">
      <div className="page-header">
        <h1>Track Shipment</h1>
        <p>Enter a tracking number to view shipment details</p>
      </div>

      <div className="recent-section">
        <h2>Track Your Shipment</h2>

        <div
          style={{
            display: "flex",
            gap: "12px",
            marginTop: "20px",
          }}
        >
          <input
            type="text"
            placeholder="e.g. SHP-234C9E56"
            value={trackingNumber}
            onChange={(e) => setTrackingNumber(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                trackShipment();
              }
            }}
            style={{
              flex: 1,
              padding: "12px",
              border: "1px solid #d1d5db",
              borderRadius: "8px",
              fontSize: "16px",
            }}
          />

          <button
            onClick={trackShipment}
            disabled={loading}
            style={{
              padding: "12px 24px",
              border: "none",
              borderRadius: "8px",
              background: "#4338ca",
              color: "white",
              fontWeight: "600",
              cursor: loading ? "not-allowed" : "pointer",
            }}
          >
            {loading ? "Searching..." : "Track"}
          </button>
        </div>

        {error && (
          <p
            style={{
              color: "#dc2626",
              marginTop: "16px",
            }}
          >
            {error}
          </p>
        )}

        {shipment && (
          <div style={{ marginTop: "30px" }}>
            <h2>Shipment Details</h2>

            <div
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 1fr",
                gap: "20px",
                marginTop: "20px",
              }}
            >
              <div>
                <strong>Tracking Number</strong>
                <p>{shipment.tracking_number}</p>
              </div>

              <div>
                <strong>Customer</strong>
                <p>{shipment.customer_name}</p>
              </div>

              <div>
                <strong>Origin</strong>
                <p>{shipment.origin}</p>
              </div>

              <div>
                <strong>Destination</strong>
                <p>{shipment.destination}</p>
              </div>

              <div>
                <strong>Status</strong>
                <p className="status">{shipment.status}</p>
              </div>

              <div>
                <strong>Created At</strong>
                <p>
                  {new Date(shipment.created_at).toLocaleString()}
                </p>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default TrackShipment;