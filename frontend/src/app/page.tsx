import type { Metadata } from "next";
import { App } from "@/components/shell/app";

// The dashboard is behind the password: never indexed (signed-out visitors are redirected to /login).
export const metadata: Metadata = {
  robots: { index: false, follow: false },
};

export default function Page() {
  return <App />;
}
