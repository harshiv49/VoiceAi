import { useState, useEffect } from "react";
import { fetchWithAuth } from "../utils/api";
import API_BASE_URL from "../config/api";

type Props = {
  request: {
    request_id: string;
    query_text: string;
  };
  onClose: () => void;
  onResolved: () => void;
};

export default function ResolveModal({ request, onClose, onResolved }: Props) {
  const [resolutionText, setResolutionText] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Auto-hide error messages after 5 seconds
  useEffect(() => {
    if (error) {
      const timer = setTimeout(() => {
        setError(null);
      }, 5000); // 5 seconds

      return () => clearTimeout(timer); // Cleanup timer on unmount or error change
    }
  }, [error]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      const username = localStorage.getItem("username");
      if (!username) throw new Error("Username not found in storage");

      const res = await fetchWithAuth(
        `${API_BASE_URL}/api/supervisor/resolve-request`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            request_id: request.request_id,
            resolution_text: resolutionText,
            supervisor_username: username,
          }),
        }
      );

      if (!res.ok) {
        // Try to parse JSON and extract a `detail` message if present
        let errMsg: string | null = null;
        try {
          const json = await res.json();
          if (json && typeof json === "object") {
            // Prefer `detail` field when available
            if (json.detail) errMsg = String(json.detail);
            else errMsg = JSON.stringify(json);
          }
        } catch (e) {
          // Not JSON, fall back to text
          try {
            const txt = await res.text();
            errMsg = txt;
          } catch (e) {
            errMsg = null;
          }
        }

        throw new Error(errMsg || `Failed to resolve: ${res.status}`);
      }

      onResolved();
      onClose();
    } catch (err: any) {
      setError(err?.message || "An unknown error occurred");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-lg shadow-xl p-6 w-full max-w-lg">
        <h3 className="text-lg font-semibold mb-2">Resolve Request</h3>
        <p className="text-sm text-gray-600 mb-4">
          <strong>Question:</strong> {request.query_text}
        </p>

        {error && <div className="text-sm text-red-500 mb-4">{error}</div>}

        <form onSubmit={handleSubmit}>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            Your Answer
          </label>
          <textarea
            value={resolutionText}
            onChange={(e) => setResolutionText(e.target.value)}
            className="w-full p-2 border rounded mb-4"
            rows={4}
            required
          />
          <div className="flex justify-end gap-4">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm rounded border hover:bg-gray-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={loading}
              className="px-4 py-2 bg-blue-600 text-white rounded text-sm hover:bg-blue-700 disabled:opacity-50"
            >
              {loading ? "Submitting..." : "Submit Resolution"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
