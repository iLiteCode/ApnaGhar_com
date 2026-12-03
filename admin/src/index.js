import React from "react";
import ReactDOM from "react-dom";
import App from "./App.jsx";
import "bootstrap/dist/css/bootstrap.min.css";
import axios from "axios";

// Posting from the Admin panel identifies the admin, so website feature switches and maintenance mode never block it.
axios.interceptors.request.use((config) => {
  const token = sessionStorage.getItem("token");
  if (token && /\/cust_api\/(post_property|add_property_images|update_property)/.test(config.url || "")) config.headers.Authorization = `Token ${token}`;
  return config;
});

ReactDOM.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
  
  document.getElementById("root")
);