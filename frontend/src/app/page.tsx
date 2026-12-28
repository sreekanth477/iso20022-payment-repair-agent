import Workbench from "@/components/workbench";
import WorkbenchErrorBoundary from "@/components/workbench-error-boundary";
export default function Home() { return <WorkbenchErrorBoundary><Workbench /></WorkbenchErrorBoundary>; }
