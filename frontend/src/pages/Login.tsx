import { useState } from "react";
import { Link } from "react-router-dom";

import { errorMessage } from "../api";
import { useAuth } from "../auth";

function Login() {
  const { login, register } = useAuth();

  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");

    if (mode === "register" && !name.trim()) {
      setError("Please enter your name.");
      return;
    }
    if (!email.trim() || !password) {
      setError("Please enter your email and password.");
      return;
    }

    try {
      setBusy(true);
      if (mode === "login") {
        await login(email.trim(), password);
      } else {
        await register(name.trim(), email.trim(), password);
      }
    } catch (err) {
      setError(errorMessage(err, "Something went wrong. Is the auth service running?"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={page}>
      <form onSubmit={submit} style={card}>
        <div style={{ fontSize: 26, fontWeight: "bold" }}>ShipTrack</div>
        <p style={{ color: "#6b7280", margin: "6px 0 24px" }}>
          {mode === "login" ? "Sign in to continue" : "Create a customer account"}
        </p>

        {mode === "register" && (
          <input
            placeholder="Full name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            style={input}
          />
        )}

        <input
          type="email"
          placeholder="Email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          style={input}
          autoComplete="email"
        />

        <input
          type="password"
          placeholder={mode === "register" ? "Password (min 8 characters)" : "Password"}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          style={input}
          autoComplete={mode === "login" ? "current-password" : "new-password"}
        />

        {error && <p style={{ color: "#dc2626", marginBottom: 12 }}>{error}</p>}

        <button type="submit" disabled={busy} style={button}>
          {busy ? "Please wait..." : mode === "login" ? "Sign in" : "Create account"}
        </button>

        <p style={{ marginTop: 18, fontSize: 14, color: "#4b5563" }}>
          {mode === "login" ? "New customer? " : "Already have an account? "}
          <a
            href="#"
            onClick={(e) => {
              e.preventDefault();
              setMode(mode === "login" ? "register" : "login");
              setError("");
            }}
            style={{ color: "#4338ca", fontWeight: 600 }}
          >
            {mode === "login" ? "Create an account" : "Sign in"}
          </a>
        </p>

        <p style={{ marginTop: 10, fontSize: 14 }}>
          <Link to="/track" style={{ color: "#4338ca" }}>
            Track a parcel without signing in →
          </Link>
        </p>
      </form>
    </div>
  );
}

const page: React.CSSProperties = {
  minHeight: "100vh",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  background: "#f5f7fb",
};

const card: React.CSSProperties = {
  width: 380,
  background: "white",
  border: "1px solid #e5e7eb",
  borderRadius: 12,
  padding: 32,
  display: "flex",
  flexDirection: "column",
};

const input: React.CSSProperties = {
  padding: 12,
  border: "1px solid #d1d5db",
  borderRadius: 8,
  fontSize: 15,
  marginBottom: 12,
};

const button: React.CSSProperties = {
  padding: 12,
  border: "none",
  borderRadius: 8,
  background: "#4338ca",
  color: "white",
  fontWeight: 600,
  fontSize: 15,
  cursor: "pointer",
};

export default Login;
