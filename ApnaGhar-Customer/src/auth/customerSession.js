// A successful sign-in answers with a signed `session_token`. It is kept for this browser tab and sent with payment and receipt requests,
// so the server knows who is asking instead of trusting a typed user id.
import axios from "axios";

const KEY = "sessionToken";

axios.interceptors.response.use((response) => {
  const token = response && response.data && response.data.session_token;
  if (token) sessionStorage.setItem(KEY, token);
  return response;
});

export const sessionToken = () => sessionStorage.getItem(KEY) || "";
