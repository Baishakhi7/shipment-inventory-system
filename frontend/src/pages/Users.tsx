import { useEffect, useState } from "react";

import { authApi, errorMessage } from "../api";
import { useAuth } from "../auth";

interface UserRow {
  id: number;
  name: string;
  email: string;
  role: string;
  is_active: boolean;
}

// Admin-only page: create staff accounts, switch accounts on/off
function Users() {
  const { user: me } = useAuth();

  const [users, setUsers] = useState<UserRow[]>([]);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("staff");

  const load = async () => {
    try {
      const response = await authApi.get("/auth/users");
      setUsers(response.data);
    } catch (err) {
      setError(errorMessage(err, "Unable to load users."));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSuccess("");
    try {
      await authApi.post("/auth/users", { name, email, password, role });
      setSuccess(`Created ${role} account for ${email}`);
      setName("");
      setEmail("");
      setPassword("");
      await load();
    } catch (err) {
      setError(errorMessage(err, "Unable to create user."));
    }
  };

  const toggleActive = async (u: UserRow) => {
    setError("");
    try {
      await authApi.patch(`/auth/users/${u.id}/active`, null, {
        params: { active: !u.is_active },
      });
      await load();
    } catch (err) {
      setError(errorMessage(err, "Unable to update user."));
    }
  };

  return (
    <div className="dashboard">
      <div className="page-header">
        <h1>Users</h1>
        <p>Create staff accounts and manage access</p>
      </div>

      {error && <p style={{ color: "#dc2626", marginBottom: 16 }}>{error}</p>}
      {success && <p style={{ color: "#166534", marginBottom: 16 }}>{success}</p>}

      <form onSubmit={createUser} className="recent-section" style={{ marginBottom: 24 }}>
        <h2>Add user</h2>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr 140px auto", gap: 12 }}>
          <input placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} style={input} />
          <input placeholder="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} style={input} />
          <input placeholder="Password (min 8)" type="password" value={password} onChange={(e) => setPassword(e.target.value)} style={input} />
          <select value={role} onChange={(e) => setRole(e.target.value)} style={input}>
            <option value="staff">staff</option>
            <option value="admin">admin</option>
            <option value="customer">customer</option>
          </select>
          <button type="submit" style={button}>Add</button>
        </div>
      </form>

      <div className="recent-section">
        <h2>All users</h2>
        <div className="shipment-list">
          {users.map((u) => (
            <div key={u.id} className="shipment-row" style={{ gridTemplateColumns: "1fr 1.5fr 0.7fr 0.7fr" }}>
              <span>{u.name}</span>
              <span>{u.email}</span>
              <span className="status created">{u.role}</span>
              <span>
                {u.id === me?.id ? (
                  <em style={{ color: "#6b7280" }}>you</em>
                ) : (
                  <button onClick={() => toggleActive(u)} style={u.is_active ? smallDanger : smallButton}>
                    {u.is_active ? "Disable" : "Enable"}
                  </button>
                )}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

const input: React.CSSProperties = { padding: 10, border: "1px solid #d1d5db", borderRadius: 8 };
const button: React.CSSProperties = { padding: "10px 18px", border: "none", borderRadius: 8, background: "#4338ca", color: "white", fontWeight: 600, cursor: "pointer" };
const smallButton: React.CSSProperties = { ...button, padding: "6px 12px", fontSize: 13 };
const smallDanger: React.CSSProperties = { ...smallButton, background: "#dc2626" };

export default Users;
