import { BrowserRouter, Routes, Route } from "react-router-dom";

import Sidebar from "./components/Sidebar";
import Navbar from "./components/Navbar";

import Dashboard from "./pages/Dashboard";
import Shipments from "./pages/Shipments";
import TrackShipment from "./pages/TrackShipment";
import Inventory from "./pages/Inventory";

function App() {
  return (
    <BrowserRouter>
      <div className="app">

        <Sidebar />

        <div className="main-area">

          <Navbar />

          <main>
            <Routes>

              <Route
                path="/"
                element={<Dashboard />}
              />

              <Route
                path="/shipments"
                element={<Shipments />}
              />

              <Route
                path="/track"
                element={<TrackShipment />}
              />

              <Route
                path="/inventory"
                element={<Inventory />}
              />

            </Routes>
          </main>

        </div>

      </div>
    </BrowserRouter>
  );
}

export default App;