// Central theme provider: "light" | "dark" | "system". Sets <html data-theme="light|dark"> (resolved) so the
// overrides in theme.css apply. The preference is stored in localStorage; the same key is read by an inline
// script in public/index.html before first paint, so there is no white flash.
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useSite } from "../site/siteConfig";

export const THEME_KEY = "apnaghar_theme";
const MODES = ["light", "dark", "system"];

const readMode = () => {
  try {
    const v = localStorage.getItem(THEME_KEY);
    return MODES.includes(v) ? v : "light";
  } catch (e) {
    return "light";
  }
};

const systemDark = () =>
  typeof window !== "undefined" && !!window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;

const ThemeContext = createContext({ mode: "light", resolved: "light", setMode: () => {} });

export const ThemeProvider = ({ children }) => {
  const [mode, setModeState] = useState(readMode);
  const [sysDark, setSysDark] = useState(systemDark);

  useEffect(() => {
    if (!window.matchMedia) return undefined;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const on = (e) => setSysDark(e.matches);
    if (mq.addEventListener) mq.addEventListener("change", on);
    else mq.addListener(on);
    return () => {
      if (mq.removeEventListener) mq.removeEventListener("change", on);
      else mq.removeListener(on);
    };
  }, []);

  const allowDark = useSite().on("dark_mode");        // switched off: light is shown, the saved choice is kept
  const resolved = !allowDark ? "light" : mode === "system" ? (sysDark ? "dark" : "light") : mode;

  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute("data-theme", resolved);
    root.style.colorScheme = resolved;
    root.classList.add("theme-anim"); // transitions only while toggling, never on first paint
    const id = setTimeout(() => root.classList.remove("theme-anim"), 350);
    return () => clearTimeout(id);
  }, [resolved]);

  const setMode = useCallback((m) => {
    if (!MODES.includes(m)) return;
    try { localStorage.setItem(THEME_KEY, m); } catch (e) { /* ignore */ }
    setModeState(m);
  }, []);

  const value = useMemo(() => ({ mode, resolved, setMode }), [mode, resolved, setMode]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
};

export const useTheme = () => useContext(ThemeContext);
