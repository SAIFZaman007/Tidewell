import type { Metadata } from "next";
import Link from "next/link";
import { ACTION_CLASS, ErrorScreen, HomeIcon } from "./error-screen";

export const metadata: Metadata = { title: "Page not found | Tidewell Appliance Repair" };

/** Any address that does not exist. */
export default function NotFound() {
  return (
    <ErrorScreen
      code="404"
      title="Page Not Found"
      message="The page you are looking for might have been removed, had its name changed, or is temporarily unavailable."
      action={
        <Link href="/" className={ACTION_CLASS}>
          <HomeIcon />
          Go to Homepage
        </Link>
      }
    />
  );
}
