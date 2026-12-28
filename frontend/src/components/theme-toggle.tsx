"use client";

import { Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";

type Theme = "dark" | "light";

export default function ThemeToggle() {
  const [theme, setTheme] = useState<Theme | null>(null);

  useEffect(() => {
    const active = document.documentElement.dataset.theme;
    setTheme(active === "light" ? "light" : "dark");
  }, []);

  function toggleTheme() {
    const root = document.documentElement;
    const current = theme ?? (root.dataset.theme === "light" ? "light" : "dark");
    const next: Theme = current === "dark" ? "light" : "dark";
    root.classList.toggle("dark", next === "dark");
    root.dataset.theme = next;
    try {
      localStorage.setItem("iso20022-workbench-theme", next);
    } catch {
      // Keep the active theme for this page even when storage is unavailable.
    }
    setTheme(next);
  }

  const action = theme === "dark" ? "Switch to light theme" : theme === "light" ? "Switch to dark theme" : "Toggle workbench theme";

  return (
    <button className="theme-toggle" type="button" onClick={toggleTheme} aria-label={action} title={action}>
      <span className="theme-toggle-icons" aria-hidden="true"><Moon className="theme-moon" size={14} /><Sun className="theme-sun" size={14} /></span>
      <span className="theme-label-dark" aria-hidden="true">Dark</span>
      <span className="theme-label-light" aria-hidden="true">Light</span>
    </button>
  );
}
