import { useAuth } from "../context/AuthContext";

type Props = {
  onLogout?: () => void;
};

export default function Header({ onLogout }: Props) {
  const { username, onlineUsers } = useAuth();
  const displayName =
    username || localStorage.getItem("username") || "Supervisor";

  return (
    <header className="bg-white border-b border-gray-200 px-8 py-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-semibold text-gray-800">
            Welcome back, {displayName}
          </h2>
          <p className="text-gray-600 text-sm">
            Swagat AI — monitor incoming requests, resolve customer queries.
          </p>
        </div>

        <div className="flex items-center gap-4">
          {/* Show number of connected supervisors instead of notification/profile */}
          <div className="text-sm text-gray-600">
            Online: {onlineUsers?.length ?? 0}
          </div>
          {onLogout && (
            <button
              onClick={onLogout}
              className="ml-4 px-3 py-1 text-sm rounded border hover:bg-gray-50"
            >
              Logout
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
