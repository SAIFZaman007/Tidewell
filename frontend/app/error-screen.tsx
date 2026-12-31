import Image from "next/image";
import type { ReactNode } from "react";

/**
 * Full-screen 404 and 500 page, built to the supplied designs: an illustration, the
 * status code, a title, one line of help and one action, over the sky-houses-waves
 * background. Colours are sampled from the design files.
 * Used by not-found.tsx, error.tsx and global-error.tsx.
 */

const ART = {
  "404": { src: "/error-404.webp", width: 1300, height: 600 },
  "500": { src: "/error-500.webp", width: 1200, height: 570 },
};

export const ACTION_CLASS =
  "inline-flex items-center gap-3 rounded-xl bg-[#046dc6] px-7 py-3.5 text-lg font-semibold text-white shadow-lg shadow-[#046dc6]/30 transition hover:bg-[#02346b] focus-visible:outline-offset-4";

export function ErrorScreen({
  code,
  title,
  message,
  action,
}: {
  code: "404" | "500";
  title: string;
  message: string;
  action: ReactNode;
}) {
  const art = ART[code];
  return (
    <main className="relative isolate flex min-h-dvh flex-col items-center justify-center overflow-hidden px-4 pt-10 pb-40 text-center sm:pb-48">
      {/* As in the design: the houses-and-waves image runs along the bottom edge at full
          width, and the sky above continues the image's top edge colours. */}
      <div
        aria-hidden
        className="absolute inset-0 -z-10 bg-[linear-gradient(90deg,#88d8ff,#c8ebff_30%,#d8f1ff_50%,#ade4ff_70%,#a9e2fe)]"
      />
      {/* The white glow behind the content, as in the design: the illustrations' light
          backdrop melts into it instead of showing as a hazy patch. */}
      <div
        aria-hidden
        className="absolute inset-0 -z-10 bg-[radial-gradient(ellipse_60%_50%_at_50%_38%,#ffffff_0%,rgba(255,255,255,0.9)_40%,rgba(255,255,255,0)_100%)]"
      />
      <Image
        src="/error-background.webp"
        alt=""
        width={4344}
        height={1448}
        priority
        quality={90}
        sizes="100vw"
        // The top edge fades into the sky, so there is no seam where the image starts.
        className="absolute inset-x-0 bottom-0 -z-10 h-auto min-h-48 w-full object-cover object-[right_bottom] [mask-image:linear-gradient(to_bottom,transparent,black_35%)]"
      />
      <Image
        src={art.src}
        alt=""
        width={art.width}
        height={art.height}
        priority
        className="h-auto w-[min(34rem,90vw)]"
      />
      <p className="mt-2 text-8xl leading-none font-extrabold tracking-tight text-[#024688] sm:text-9xl">
        {code}
      </p>
      <h1 className="mt-3 text-3xl font-bold text-[#02346b] sm:text-5xl">{title}</h1>
      <p className="mt-4 max-w-xl text-lg text-[#3a5077] sm:text-xl">{message}</p>
      <div className="mt-8">{action}</div>
    </main>
  );
}

export function HomeIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className="h-6 w-6 fill-current">
      <path d="M12 3 2 11.5h3V21h5.5v-6h3v6H19v-9.5h3z" />
    </svg>
  );
}

export function RetryIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className="h-6 w-6 fill-none stroke-current stroke-[2.5]">
      <path
        d="M4 12a8 8 0 0 1 13.7-5.7L20 8M20 4v4h-4M20 12a8 8 0 0 1-13.7 5.7L4 16M4 20v-4h4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
