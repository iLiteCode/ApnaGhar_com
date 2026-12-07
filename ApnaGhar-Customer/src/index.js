import React from "react";
import "./App.css";
import "./navfeatures/theme.css";
import ReactDOM from "react-dom";
import App from "./App";
import "./auth/accountGuard";
import "./auth/customerSession";
import "slick-carousel/slick/slick.css";
import "slick-carousel/slick/slick-theme.css";


ReactDOM.render(
	<React.StrictMode>
		<App />
	</React.StrictMode>,
	document.getElementById("root")
);

// Ignore the harmless "ResizeObserver loop" browser warning in development
// const isResizeObserverError = (message = "") =>
// 	typeof message === "string" && message.includes("ResizeObserver loop");

// window.addEventListener(
// 	"error",
// 	(event) => {
// 		if (isResizeObserverError(event.message)) {
// 			event.stopImmediatePropagation();
// 			event.preventDefault();
// 		}
// 	},
// 	true
// );


