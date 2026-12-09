import { Link } from "react-router-dom";

import { isStaff, useAuth } from "../auth";

// Each role only sees the pages it can use.
// (This is just for a tidy UI - the REAL protection is in the backend,
// which checks the token on every request.)
function Sidebar() {
  const { user } = useAuth();

  return (
    <aside className="sidebar">
      <div className="logo">
        ShipTrack
      </div>

      <nav>
        {isStaff(user) && <Link to="/">Dashboard</Link>}
        <Link to="/shipments">{isStaff(user) ? "Shipments" : "My Shipments"}</Link>
        <Link to="/track">Track Shipment</Link>
        {isStaff(user) && <Link to="/inventory">Inventory</Link>}
        {user?.role === "admin" && <Link to="/users">Users</Link>}
      </nav>
    </aside>
  );
}

export default Sidebar;
