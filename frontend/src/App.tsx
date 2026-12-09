import { BrowserRouter, Navigate, Routes, Route } from "react-router-dom";

import { AuthProvider, isStaff, useAuth } from "./auth";

import Sidebar from "./components/Sidebar";
import Navbar from "./components/Navbar";

import Dashboard from "./pages/Dashboard";
import Shipments from "./pages/Shipments";
import TrackShipment from "./pages/TrackShipment";
import Inventory from "./pages/Inventory";
import Login from "./pages/Login";
import Users from "./pages/Users";

function AppRoutes() {
  const { user } = useAuth();

  // NOT LOGGED IN: only the login page and public tracking
  if (!user) {
    return (
      <Routes>
        <Route
          path="/track"
          element={
            <div style={{ maxWidth: 900, margin: "0 auto" }}>
              <TrackShipment />
            </div>
          }
        />
        <Route
          path="/track/:trackingNumber"
          element={
            <div style={{ maxWidth: 900, margin: "0 auto" }}>
              <TrackShipment />
            </div>
          }
        />
        <Route path="*" element={<Login />} />
      </Routes>
    );
  }

  // LOGGED IN: the normal layout, pages depend on the role
  const staff = isStaff(user);
  const home = staff ? "/" : "/shipments";

  return (
    <div className="app">
      <Sidebar />

      <div className="main-area">
        <Navbar />

        <main>
          <Routes>
            <Route path="/" element={staff ? <Dashboard /> : <Navigate to={home} replace />} />
            <Route path="/shipments" element={<Shipments />} />
            <Route path="/track" element={<TrackShipment />} />
            <Route path="/track/:trackingNumber" element={<TrackShipment />} />
            <Route path="/inventory" element={staff ? <Inventory /> : <Navigate to={home} replace />} />
            <Route path="/users" element={user.role === "admin" ? <Users /> : <Navigate to={home} replace />} />
            <Route path="*" element={<Navigate to={home} replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
