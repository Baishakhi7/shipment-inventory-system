import { useEffect, useState } from "react";
import axios from "axios";

interface InventoryItem {
  id: number;
  sku: string;
  product_name: string;
  quantity: number;
  reserved_quantity: number;
}

function Inventory() {
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    fetchInventory();
  }, []);

  const fetchInventory = async () => {
    try {
      const response = await axios.get(
        "http://localhost:8001/inventory/"
      );

      setItems(response.data);
    } catch (error) {
      setError("Unable to load inventory.");
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return <p>Loading inventory...</p>;
  }

  if (error) {
    return <p>{error}</p>;
  }

  return (
    <div className="dashboard">
      <div className="page-header">
        <h1>Inventory</h1>
        <p>Manage product stock and availability</p>
      </div>

      <div className="recent-section">
        <h2>Inventory Items</h2>

        {items.length === 0 ? (
          <p>No inventory items found.</p>
        ) : (
          <div className="shipment-list">
            {items.map((item) => (
              <div className="shipment-row" key={item.id}>
                <span>{item.sku}</span>

                <span>{item.product_name}</span>

                <span>
                  Available: {item.quantity - item.reserved_quantity}
                </span>

                <span>
                  Total: {item.quantity}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export default Inventory;