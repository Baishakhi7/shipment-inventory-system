import { Link } from "react-router-dom";

function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="logo">
        ShipTrack
      </div>

      <nav>
        <Link to="/">Dashboard</Link>
        <Link to="/shipments">Shipments</Link>
        <Link to="/track">Track Shipment</Link>
        <Link to="/inventory">Inventory</Link>
      </nav>
    </aside>
  );
}

export default Sidebar;