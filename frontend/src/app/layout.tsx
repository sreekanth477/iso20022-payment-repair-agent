import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = { title: "ISO 20022 · Operations Workbench", description: "Agentic payment repair operations and maker-checker workbench" };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) { return <html lang="en"><body>{children}</body></html>; }
