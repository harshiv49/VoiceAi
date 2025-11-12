import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { fetchWithAuth } from "../utils/api";
import API_BASE_URL from "../config/api";

import ResolveModal from "./ResolveModal";
import AutoHideError from "./AutoHideError";
import { useQueryClient } from "@tanstack/react-query";

type PendingRequest = {
  query_text: string;
  caller_id: string;
  request_id: string;
  status: string;
  created_at: number;
};

async function fetchPending() {
  const res = await fetchWithAuth(`${API_BASE_URL}/api/requests/pending`);
  if (res.status === 401) {
    // Unauthorized, token might be invalid
    // TODO: Add proper logout logic here
    localStorage.removeItem("token");
    window.location.reload(); // Force a reload to show the login page
    throw new Error("Unauthorized");
  }
  if (!res.ok) throw new Error(`Failed to load: ${res.status}`);
  return res.json();
}

export default function PendingTable() {
  const [openId, setOpenId] = useState<string | null>(null);
  const [resolvingRequest, setResolvingRequest] =
    useState<PendingRequest | null>(null);
  const [searchTerm, setSearchTerm] = useState("");
  const queryClient = useQueryClient();

  const query = useQuery<PendingRequest[]>({
    queryKey: ["pendingRequests"],
    queryFn: fetchPending,
    // keep data fresh for 10s and refetch in background
    staleTime: 10000,
    refetchInterval: 10000,
  });

  const pending: PendingRequest[] = query.data ?? [];
  const isFetching = query.isFetching;
  const error = query.error;

  // Filter pending requests based on search term
  const filteredPending = pending.filter((r) => {
    const searchLower = searchTerm.toLowerCase();
    return (
      r.request_id.toLowerCase().includes(searchLower) ||
      r.query_text.toLowerCase().includes(searchLower) ||
      r.caller_id.toLowerCase().includes(searchLower) ||
      r.status.toLowerCase().includes(searchLower)
    );
  });

  function handleResolved() {
    queryClient.invalidateQueries({ queryKey: ["pendingRequests"] });
  }

  return (
    <>
      <div className="bg-white rounded-lg shadow-sm p-6 border border-gray-200">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold text-gray-900">
            Pending Requests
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
          <AutoHideError error={error} className="text-sm text-red-500 mb-4" />
        )}

        <div className="mb-4">
          <input
            type="text"
            placeholder="Search by request ID, query, caller, or status..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        <div className="overflow-x-auto">
          <table className="min-w-full table-auto">
            <thead>
              <tr className="text-left text-xs text-gray-500 border-b">
                <th className="px-3 py-2">#</th>
                <th className="px-3 py-2">Request ID</th>
                <th className="px-3 py-2">Query</th>
                <th className="px-3 py-2">Caller</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredPending.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-3 py-4 text-sm text-gray-500">
                    No pending requests
                  </td>
                </tr>
              )}

              {filteredPending.map((r: PendingRequest, idx: number) => (
                <React.Fragment key={r.request_id}>
                  <tr
                    className="hover:bg-gray-50 cursor-pointer"
                    onClick={() =>
                      setOpenId(openId === r.request_id ? null : r.request_id)
                    }
                  >
                    <td className="px-3 py-3 align-top">{idx + 1}</td>
                    <td className="px-3 py-3 align-top text-sm text-gray-600 font-mono">
                      {r.request_id.substring(0, 8)}...
                    </td>
                    <td className="px-3 py-3 align-top text-sm text-gray-900">
                      {r.query_text}
                    </td>
                    <td className="px-3 py-3 align-top text-sm text-gray-600">
                      {r.caller_id}
                    </td>
                    <td className="px-3 py-3 align-top text-sm">
                      <span className="px-2 py-1 rounded-full bg-yellow-100 text-yellow-700 text-xs font-medium">
                        {r.status}
                      </span>
                    </td>
                    <td className="px-3 py-3 align-top">
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          setResolvingRequest(r);
                        }}
                        className="px-3 py-1 text-sm rounded bg-blue-500 text-white hover:bg-blue-600"
                      >
                        Answer
                      </button>
                    </td>
                  </tr>
                  {openId === r.request_id && (
                    <tr>
                      <td
                        colSpan={6}
                        className="px-3 py-3 bg-gray-50 text-sm text-gray-700"
                      >
                        <div className="flex flex-col gap-2">
                          <div>
                            <strong>Query:</strong> {r.query_text}
                          </div>
                          <div>
                            <strong>Caller:</strong> {r.caller_id}
                          </div>
                          <div>
                            <strong>Request ID:</strong> {r.request_id}
                          </div>
                          <div>
                            <strong>Created at:</strong>{" "}
                            {new Date(r.created_at * 1000).toLocaleString()}
                          </div>
                        </div>
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              ))}
            </tbody>
          </table>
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
