"use client";

import { Component, type ErrorInfo, type ReactNode } from "react";

type Props = { children: ReactNode };
type State = { error: Error | null };

export default class WorkbenchErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State { return { error }; }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Workbench render failed", error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return <main className="workbench-error" role="alert"><div><strong>The workbench could not render.</strong><p>{this.state.error.message || "An unexpected client error occurred."}</p><p>Refresh the page. If the issue continues, check the browser console and API connection.</p><button type="button" onClick={() => window.location.reload()}>Reload workbench</button></div></main>;
  }
}
