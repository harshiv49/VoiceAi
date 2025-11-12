import { useState } from "react";
import Sidebar from "./components/Sidebar";
import Header from "./components/Header";
import Dashboard from "./components/Dashboard";
import AuthPage from "./components/AuthPage";
import PastRequests from "./components/PastRequests";
import { useAuth } from "./context/AuthContext";

function App() {
  const [activeTab, setActiveTab] = useState("dashboard");
  const { token, logout } = useAuth();

  if (!token) {
    return <AuthPage />;
  }

  return (
    <div className="flex min-h-screen bg-gray-50">
      <Sidebar activeTab={activeTab} setActiveTab={setActiveTab} />
      <div className="flex-1">
        <Header onLogout={logout} />
        <main>
          {activeTab === "dashboard" && <Dashboard />}
          {activeTab === "analytics" && <PastRequests />}
        </main>
      </div>
    </div>
  );
}

export default App;
