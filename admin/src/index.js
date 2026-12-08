import React from "react";
import ReactDOM from "react-dom";
import App from "./App.jsx";
import "bootstrap/dist/css/bootstrap.min.css";
import { installApiAuth } from "./apiAuth";

// Calls from the Admin panel identify the admin: the server checks permissions, and website feature switches never block it.
installApiAuth();

ReactDOM.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
  
  document.getElementById("root")
);