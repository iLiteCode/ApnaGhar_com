// A successful sign-in answers with a signed `session_token`. It is kept for this browser tab and sent with payment and receipt requests,
// so the server knows who is asking instead of trusting a typed user id.
// It also travels as the X-Customer-Session header on every call to our own API: the server blanks owner / builder phone numbers
// in its answers except on the caller's own listings and profile, and it needs this header to recognise those.
import axios from "axios";

const KEY = "sessionToken";
const API = process.env.REACT_APP_API_URL || "";
export const SESSION_HEADER = "X-Customer-Session";

axios.interceptors.response.use((response) => {
  const token = response && response.data && response.data.session_token;
  if (token) sessionStorage.setItem(KEY, token);
  return response;
});

export const sessionToken = () => sessionStorage.getItem(KEY) || "";

// An empty API base means the website and its API share one origin, and calls are written as "/cust_api/..." or "/api/...".
const ours = (url) => (API ? String(url || "").startsWith(`${API}/`) : /^\/(cust_api|api)\//.test(String(url || "")));

axios.interceptors.request.use((config) => {
  const token = sessionToken();
  if (token && ours(config.url)) {
    config.headers = config.headers || {};
    if (!config.headers[SESSION_HEADER]) config.headers[SESSION_HEADER] = token;
  }
  return config;
});

if (typeof window !== "undefined" && window.fetch) {
  const plainFetch = window.fetch.bind(window);
  window.fetch = (input, init = {}) => {
    const token = sessionToken();
    if (token && typeof input === "string" && ours(input)) {
      const headers = new Headers(init.headers || {});
      if (!headers.has(SESSION_HEADER)) headers.set(SESSION_HEADER, token);
      return plainFetch(input, { ...init, headers });
    }
    return plainFetch(input, init);
  };
}
