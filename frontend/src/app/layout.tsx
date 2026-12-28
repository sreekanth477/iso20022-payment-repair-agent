import type { Metadata } from "next";
import "./globals.css";
import "./theme.css";
export const metadata: Metadata = { title: "ISO 20022 · Operations Workbench", description: "Agentic payment repair operations and maker-checker workbench" };
const themeInit = `try { var savedTheme = localStorage.getItem("iso20022-workbench-theme"); var initialTheme = savedTheme === "light" ? "light" : "dark"; document.documentElement.classList.toggle("dark", initialTheme === "dark"); document.documentElement.dataset.theme = initialTheme; } catch (_) { document.documentElement.classList.add("dark"); document.documentElement.dataset.theme = "dark"; }`;
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) { return <html lang="en" className="dark" data-theme="dark" suppressHydrationWarning><head><script dangerouslySetInnerHTML={{ __html: themeInit }} /></head><body>{children}</body></html>; }
