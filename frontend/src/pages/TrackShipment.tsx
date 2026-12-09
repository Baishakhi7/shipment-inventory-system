import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { shipmentApi } from "../api";

interface HistoryEntry {
  from_status: string | null;
  to_status: string;
  changed_at: string;
}

// What the PUBLIC tracking endpoint returns (customer name is masked)
interface Shipment {
  tracking_number: string;
  customer_name: string;
  origin: string;
  destination: string;
  status: string;
  created_at: string;
  updated_at: string | null;
}

function TrackShipment() {
  // Links in emails look like /track/SHP-1234ABCD - read the number from the URL
  const { trackingNumber: fromUrl } = useParams();

  const [trackingNumber, setTrackingNumber] = useState(fromUrl ?? "");
  const [shipment, setShipment] = useState<Shipment | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const trackShipment = async (number: string = trackingNumber) => {
    if (!number.trim()) {
      setError("Please enter a tracking number.");
      return;
    }

    try {
      setLoading(true);
      setError("");
      setShipment(null);

      setHistory([]);

      // Ask the backend for THIS tracking number only.
      // (Public endpoint - works without logging in.)
      const code = encodeURIComponent(number.trim().toUpperCase());

      const [details, timeline] = await Promise.all([
        shipmentApi.get(`/shipments/track/${code}`),
        shipmentApi.get(`/shipments/track/${code}/history`),
      ]);

      setShipment(details.data);
      setHistory(timeline.data);
    } catch (error: any) {
      if (error.response?.status === 404) {
        setError("Shipment not found.");
      } else {
        setError("Unable to connect to shipment service.");
      }
    } finally {
      setLoading(false);
    }
  };

  // Opened from a link -> search straight away
  useEffect(() => {
    if (fromUrl) {
      trackShipment(fromUrl);
    }
  }, [fromUrl]);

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
            onClick={() => trackShipment()}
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

            {history.length > 0 && (
              <div style={{ marginTop: "30px" }}>
                <h2>Timeline</h2>

                <ol style={{ listStyle: "none", marginTop: "16px" }}>
                  {[...history].reverse().map((entry, index) => (
                    <li
                      key={index}
                      style={{
                        display: "flex",
                        gap: "14px",
                        padding: "10px 0",
                        borderLeft: "2px solid #c7d2fe",
                        paddingLeft: "16px",
                      }}
                    >
                      <strong style={{ minWidth: "170px" }}>
                        {entry.to_status.replaceAll("_", " ")}
                      </strong>
                      <span style={{ color: "#6b7280" }}>
                        {new Date(entry.changed_at).toLocaleString()}
                      </span>
                    </li>
                  ))}
                </ol>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default TrackShipment;