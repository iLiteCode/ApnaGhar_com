import axios from "axios";

// Every call from the admin console to our own API carries the signed-in admin's token, so the server can check who is asking.
// The token is never sent anywhere else (the listing forms also call third-party services).
// A 401 / 403 answer announces itself, so the console re-reads this account's permissions straight away.
export const REFUSED_EVENT = "apnaghar:refused";

const BASE = process.env.REACT_APP_API_BASE_URL || "";
const ours = (url) => !!BASE && String(url || "").startsWith(`${BASE}/`) && !/\/api\/login\/?$/.test(url) && !/\/admin_nav\/denied$/.test(url);
const token = () => sessionStorage.getItem("token");
const announce = (status, url) => {
  if ((status === 401 || status === 403) && ours(url) && !/\/admin_nav\/me$/.test(url) && token()) window.dispatchEvent(new CustomEvent(REFUSED_EVENT));
};

export const installApiAuth = () => {
  axios.interceptors.request.use((config) => {
    const t = token();
    if (t && ours(config.url) && !config.headers.Authorization) config.headers.Authorization = `Token ${t}`;
    return config;
  });
  axios.interceptors.response.use((res) => res, (error) => {
    announce(error.response?.status, error.config?.url);
    return Promise.reject(error);
  });

  const plain = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input?.url;
    const t = token();
    let options = init;
    if (t && typeof input === "string" && ours(url)) {
      const headers = new Headers(init.headers || {});
      if (!headers.has("Authorization")) headers.set("Authorization", `Token ${t}`);
      options = { ...init, headers };
    }
    const res = await plain(input, options);
    announce(res.status, url);
    return res;
  };
};
