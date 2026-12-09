import { useAuth } from "../auth";

function Navbar() {
  const { user, logout } = useAuth();

  return (
    <header className="navbar">
      <div>
        <h2>Logistics Management</h2>
        <p>Shipment & Inventory System</p>
      </div>

      {user && (
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div className="user">
            {user.name} · {user.role}
          </div>
          <button
            onClick={logout}
            style={{
              padding: "8px 14px",
              border: "1px solid #d1d5db",
              borderRadius: 8,
              background: "white",
              cursor: "pointer",
            }}
          >
            Log out
          </button>
        </div>
      )}
    </header>
  );
}

export default Navbar;
