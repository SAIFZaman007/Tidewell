"use client"; // error boundaries must be client components

import "./globals.css"; // global-error replaces the root layout, so it loads its own styles
import { ACTION_CLASS, ErrorScreen, RetryIcon } from "./error-screen";

/** Last resort: the root layout itself failed. It must render its own document. */
export default function GlobalError({ retry }: { error: unknown; retry: () => void }) {
  return (
    <html lang="en">
      <body>
        <title>Something went wrong | Tidewell Appliance Repair</title>
        <ErrorScreen
          code="500"
          title="Internal Server Error"
          message="Something went wrong on our end. Please try again later."
          action={
            <button type="button" onClick={() => retry()} className={ACTION_CLASS}>
              <RetryIcon />
              Try Again
            </button>
          }
        />
      </body>
    </html>
  );
}
