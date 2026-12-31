"use client"; // error boundaries must be client components

import { useEffect } from "react";
import { ACTION_CLASS, ErrorScreen, RetryIcon } from "./error-screen";

/** Shown when a page fails while rendering. `retry` re-renders it. */
export default function Error({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error); // the details stay in the console, never on the page
  }, [error]);

  return (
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
  );
}
