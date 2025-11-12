import { useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchWithAuth } from "../utils/api";
import { useState } from "react";
import ResolveModal from "./ResolveModal";
import AutoHideError from "./AutoHideError";
import API_BASE_URL from "../config/api";

type ResolvedRequest = {
  request_id: string;
  query_text: string;
  caller_id: string;
  status: "resolved" | "pending_resolution" | "pending_summary";
  created_at: number;
  resolved_at?: number;
  resolved_by?: string;
  resolution_text?: string;
  assigned_to?: string;
};

async function fetchAllRequests() {
  const res = await fetchWithAuth(`${API_BASE_URL}/api/requests/all`);
  if (res.status === 401) {
    localStorage.removeItem("token");
    window.location.reload();
    throw new Error("Unauthorized");
  }
  if (!res.ok) throw new Error(`Failed to load: ${res.status}`);
  return res.json();
}

export default function PastRequests() {
  const [resolvingRequest, setResolvingRequest] =
    useState<ResolvedRequest | null>(null);
  const queryClient = useQueryClient();

  const {
    data: requests = [],
    isFetching,
    error,
  } = useQuery<ResolvedRequest[]>({
    queryKey: ["allRequests"],
    queryFn: fetchAllRequests,
    staleTime: 60000, // Cache for 1 minute
  });

  function handleResolved() {
    queryClient.invalidateQueries({ queryKey: ["allRequests"] });
    queryClient.invalidateQueries({ queryKey: ["pendingRequests"] });
  }

  const isPending = (status: string) =>
    status === "pending_resolution" || status === "pending_summary";

  return (
    <>
      <div className="p-8">
        <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-lg font-semibold text-gray-900">
              All Requests
            </h3>
            <div className="text-sm text-gray-500">
              {isFetching ? (
                <span className="italic">Refreshing…</span>
              ) : (
                <span>Up to date</span>
              )}
            </div>
          </div>

          {error && (
            <AutoHideError
              error={error}
              className="text-sm text-red-500 mb-4"
            />
          )}

          <div className="overflow-x-auto">
            <table className="min-w-full table-auto">
              <thead>
                <tr className="text-left text-xs text-gray-500 border-b">
                  <th className="px-3 py-2">Query</th>
                  <th className="px-3 py-2">Resolution</th>
                  <th className="px-3 py-2">Caller</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Resolved By</th>
                  <th className="px-3 py-2">Date</th>
                  <th className="px-3 py-2">Actions</th>
                </tr>
              </thead>
              <tbody>
                {requests.length === 0 && !isFetching && (
                  <tr>
                    <td
                      colSpan={7}
                      className="px-3 py-4 text-center text-sm text-gray-500"
                    >
                      No requests found.
                    </td>
                  </tr>
                )}
                {requests.map((r) => (
                  <tr key={r.request_id} className="hover:bg-gray-50 border-b">
                    <td className="px-3 py-3 align-top text-sm text-gray-800">
                      {r.query_text}
                    </td>
                    <td className="px-3 py-3 align-top text-sm text-gray-600">
                      {r.resolution_text || "-"}
                    </td>
                    <td className="px-3 py-3 align-top text-sm text-gray-600">
                      {r.caller_id}
                    </td>
                    <td className="px-3 py-3 align-top text-sm">
                      <span
                        className={`px-2 py-1 rounded-full text-xs font-medium ${
                          r.status === "resolved"
                            ? "bg-green-100 text-green-700"
                            : r.status === "pending_resolution"
                            ? "bg-yellow-100 text-yellow-700"
                            : "bg-blue-100 text-blue-700"
                        }`}
                      >
                        {r.status}
                      </span>
                    </td>
                    <td className="px-3 py-3 align-top text-sm text-gray-600">
                      {r.resolved_by || "-"}
                    </td>
                    <td className="px-3 py-3 align-top text-sm text-gray-600">
                      {r.resolved_at
                        ? new Date(r.resolved_at * 1000).toLocaleString()
                        : new Date(r.created_at * 1000).toLocaleString()}
                    </td>
                    <td className="px-3 py-3 align-top">
                      {isPending(r.status) && (
                        <button
                          onClick={() => setResolvingRequest(r)}
                          className="px-3 py-1 text-sm rounded bg-blue-500 text-white hover:bg-blue-600"
                        >
                          Answer
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
      {resolvingRequest && (
        <ResolveModal
          request={resolvingRequest}
          onClose={() => setResolvingRequest(null)}
          onResolved={handleResolved}
        />
      )}
    </>
  );
}
