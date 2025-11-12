import {
  createContext,
  useContext,
  useState,
  useEffect,
  type ReactNode,
} from "react";
import API_BASE_URL from "../config/api";

interface AuthContextType {
  token: string | null;
  username: string | null;
  onlineUsers: string[];
  login: (token: string, username: string) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [username, setUsername] = useState<string | null>(null);
  const [onlineUsers, setOnlineUsers] = useState<string[]>([]);

  useEffect(() => {
    const storedToken = localStorage.getItem("token");
    const storedUsername = localStorage.getItem("username");
    if (storedToken && storedUsername) {
      setToken(storedToken);
      setUsername(storedUsername);
    }
  }, []);

  useEffect(() => {
    if (!token || !username) return;

    // Resilient WebSocket with exponential backoff reconnects, heartbeat,
    // and page-visibility handling so reconnect attempts continue while
    // the page is in the background (subject to browser throttling).
    let ws: WebSocket | null = null;
    let heartbeatInterval: number | undefined;
    let reconnectTimer: number | undefined;
    let backoffMs = 1000; // start at 1s
    const maxBackoff = 30000; // max 30s
    let shouldReconnect = true;

    const connect = () => {
      if (!token || !username) return;
      try {
        const wsUrl = API_BASE_URL.replace("https://", "wss://").replace(
          "http://",
          "ws://"
        );
        ws = new WebSocket(`${wsUrl}/ws/presence/${username}`);
      } catch (err) {
        scheduleReconnect();
        return;
      }

      ws.onopen = () => {
        console.info("Presence WebSocket connected");
        backoffMs = 1000; // reset backoff on success
        // send a quick ping to register presence
        try {
          ws?.send("ping");
        } catch {}

        // heartbeat every 25s to keep connection alive
        heartbeatInterval = window.setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            try {
              ws.send("ping");
            } catch (e) {
              console.warn("Heartbeat send failed", e);
            }
          }
        }, 25000);
      };

      ws.onmessage = (event) => {
        if (event.data === "pong") return;
        try {
          const message = JSON.parse(event.data);
          if (message.type === "presence_update") {
            setOnlineUsers(message.online_users);
          }
        } catch (e) {
          console.error("Failed to parse ws message", e);
        }
      };

      ws.onclose = (ev) => {
        console.info("Presence WebSocket closed", ev.code, ev.reason);
        clearHeartbeat();
        if (shouldReconnect) scheduleReconnect();
      };

      ws.onerror = (err) => {
        console.error("WebSocket error:", err);
        // close will trigger reconnect scheduling via onclose
      };
    };

    const clearHeartbeat = () => {
      if (heartbeatInterval) {
        clearInterval(heartbeatInterval);
        heartbeatInterval = undefined;
      }
    };

    const scheduleReconnect = () => {
      if (!shouldReconnect) return;
      // exponential backoff with jitter
      const jitter = Math.random() * 300;
      const delay = Math.min(maxBackoff, backoffMs) + jitter;
      console.info(`Reconnecting WebSocket in ${Math.round(delay)}ms`);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      reconnectTimer = window.setTimeout(() => {
        backoffMs = Math.min(maxBackoff, backoffMs * 2);
        connect();
      }, delay);
    };

    const stopReconnecting = () => {
      shouldReconnect = false;
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = undefined;
      }
    };

    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        // try to reconnect immediately when user returns to the tab
        if ((!ws || ws.readyState === WebSocket.CLOSED) && shouldReconnect) {
          if (reconnectTimer) {
            clearTimeout(reconnectTimer);
            reconnectTimer = undefined;
          }
          // small delay to avoid thundering on tab switch
          reconnectTimer = window.setTimeout(() => connect(), 200);
        }
      }
    };

    const onOnline = () => {
      // network back, try reconnecting now
      if ((!ws || ws.readyState === WebSocket.CLOSED) && shouldReconnect)
        connect();
    };

    const onOffline = () => {
      // network offline: stop heartbeat and ensure ws closed
      clearHeartbeat();
      try {
        ws?.close();
      } catch {}
    };

    // start connection
    connect();

    // visibility & network handlers
    document.addEventListener("visibilitychange", onVisibilityChange);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);

    return () => {
      // cleanup on unmount or when token/username change
      stopReconnecting();
      document.removeEventListener("visibilitychange", onVisibilityChange);
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
      clearHeartbeat();
      try {
        ws?.close();
      } catch {}
    };
  }, [token, username]);

  const login = (newToken: string, newUsername: string) => {
    setToken(newToken);
    setUsername(newUsername);
    localStorage.setItem("token", newToken);
    localStorage.setItem("username", newUsername);
  };

  const logout = () => {
    // We'll call the backend logout endpoint here later
    setToken(null);
    setUsername(null);
    localStorage.removeItem("token");
    localStorage.removeItem("username");
  };

  return (
    <AuthContext.Provider
      value={{ token, username, onlineUsers, login, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
