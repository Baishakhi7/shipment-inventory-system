import { useEffect, useState } from "react";
import { inventoryApi, shipmentApi } from "../api";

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

interface InventoryItem {
  id: number;
  sku: string;
  product_name: string;
  quantity: number;
  reserved_quantity: number;
}

function Dashboard() {
  const [shipments, setShipments] = useState<Shipment[]>([]);
  const [inventory, setInventory] = useState<InventoryItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchDashboardData = async () => {
      try {
        const [shipmentResponse, inventoryResponse] =
          await Promise.all([
            shipmentApi.get("/shipments/"),
            inventoryApi.get("/inventory/"),
          ]);

        setShipments(shipmentResponse.data);
        setInventory(inventoryResponse.data);
      } catch (error) {
        console.error(
          "Failed to load dashboard data:",
          error
        );
      } finally {
        setLoading(false);
      }
    };

    fetchDashboardData();
  }, []);

  if (loading) {
    return (
      <div className="dashboard">
        <p>Loading dashboard...</p>
      </div>
    );
  }

  const totalShipments = shipments.length;

  // Stock rows are per warehouse, so count each SKU once
  const totalProducts = new Set(inventory.map((item) => item.sku)).size;

  // Available stock = total quantity - reserved quantity
  const availableStock = inventory.reduce(
    (total, item) =>
      total +
      (Number(item.quantity) -
        Number(item.reserved_quantity)),
    0
  );

  const deliveredShipments = shipments.filter(
    (shipment) => shipment.status === "DELIVERED"
  ).length;

  const recentShipments = [...shipments]
    .sort(
      (a, b) =>
        new Date(b.created_at).getTime() -
        new Date(a.created_at).getTime()
    )
    .slice(0, 5);

  return (
    <div className="dashboard">

      <div className="page-header">
        <div>
          <h1>Dashboard</h1>
          <p>
            Overview of your logistics operations
          </p>
        </div>
      </div>

      {/* Statistics */}

      <div className="stats-grid">

        <div className="stat-card">
          <span>Total Shipments</span>
          <h2>{totalShipments}</h2>
        </div>

        <div className="stat-card">
          <span>Total Products</span>
          <h2>{totalProducts}</h2>
        </div>

        <div className="stat-card">
          <span>Available Stock</span>
          <h2>{availableStock}</h2>
        </div>

        <div className="stat-card">
          <span>Delivered</span>
          <h2>{deliveredShipments}</h2>
        </div>

      </div>

      {/* Recent Shipments */}

      <div className="recent-section">

        <h2>Recent Shipments</h2>

        {recentShipments.length === 0 ? (
          <p>No shipments found.</p>
        ) : (
          <div className="shipment-list">

            {recentShipments.map((shipment) => (

              <div
                className="shipment-row"
                key={shipment.id}
              >

                <span>
                  {shipment.tracking_number}
                </span>

                <span>
                  {shipment.customer_name}
                </span>

                <span>
                  {shipment.origin} →{" "}
                  {shipment.destination}
                </span>

                <span
                  className={`status ${
                    shipment.status === "DELIVERED"
                      ? "delivered"
                      : shipment.status === "CREATED"
                      ? "created"
                      : "in-transit"
                  }`}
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

export default Dashboard;