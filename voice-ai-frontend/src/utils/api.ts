/**
 * A wrapper around the global `fetch` that automatically adds the
 * Authorization header with the JWT token from localStorage.
 */
export async function fetchWithAuth(
  url: string,
  options: RequestInit = {}
): Promise<Response> {
  const token = localStorage.getItem("token");

  // Prepare the headers
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.append("Authorization", `Bearer ${token}`);
  }

  // Merge the new headers back into the options
  const newOptions: RequestInit = {
    ...options,
    headers,
  };

  // Call the original fetch
  return fetch(url, newOptions);
}
