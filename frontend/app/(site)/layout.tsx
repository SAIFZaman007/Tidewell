import Image from "next/image";
import type { ReactNode } from "react";
import { ChatWidgetProvider, OpenChatButton } from "../chat-widget";
import { ScrollLink } from "../scroll-link";

/*
 * Layout of the public site: header, footer and the floating chat. It lives in the
 * (site) route group so the 404 and error pages can be full-screen without them.
 */

/** Section ids on the home page (see page.tsx). */
const NAV = [
  ["services", "Services"],
  ["prices", "Prices"],
  ["areas", "Areas"],
  ["warranty", "Warranty"],
];

export default function SiteLayout({ children }: { children: ReactNode }) {
  return (
    <ChatWidgetProvider>
      {/* Fixed height (h-18 = 4.5rem): the hero fills the rest of the screen. */}
      <header className="sticky top-0 z-20 border-b border-mist bg-white/95 backdrop-blur">
        <div className="mx-auto flex h-18 max-w-6xl items-center justify-between gap-4 px-4">
          <ScrollLink to="top" label="Tidewell Appliance Repair, back to top">
            <Image
              src="/logo-navbar.png"
              alt="Tidewell Appliance Repair"
              width={220}
              height={77}
              className="h-11 w-auto sm:h-12"
              priority
            />
          </ScrollLink>
          <nav aria-label="Main" className="hidden gap-6 text-sm font-medium md:flex">
            {NAV.map(([id, label]) => (
              <ScrollLink key={id} to={id} className="hover:text-brand-dark">
                {label}
              </ScrollLink>
            ))}
          </nav>
          <OpenChatButton className="rounded-full bg-navy px-4 py-2 text-sm font-semibold text-white hover:bg-brand-dark">
            Chat with us
          </OpenChatButton>
        </div>
      </header>

      <main className="flex-1">{children}</main>

      <footer className="relative isolate overflow-hidden border-t border-mist">
        <Image
          src="/footer-background.webp"
          alt=""
          fill
          quality={90}
          sizes="100vw"
          className="-z-10 object-cover object-bottom"
        />
        {/* Content sits on the light upper part, clear of the houses on the right. */}
        <div className="mx-auto grid max-w-6xl gap-8 px-4 pt-12 pb-28 text-sm sm:grid-cols-2 sm:pb-32 lg:grid-cols-[auto_1fr_1fr] lg:pr-80">
          <Image
            src="/logo-footer.png"
            alt="Tidewell Appliance Repair"
            width={140}
            height={121}
            className="h-24 w-auto"
          />
          <div className="space-y-2">
            <p className="font-semibold">Contact</p>
            <p>
              <a href="tel:5550100100" className="hover:text-brand-dark">
                (555) 010-0100
              </a>
            </p>
            <p>
              <a href="mailto:support@tidewell.example" className="hover:text-brand-dark">
                support@tidewell.example
              </a>
            </p>
          </div>
          <div className="space-y-2">
            <p className="font-semibold">Office hours</p>
            <p>Monday to Friday 8:00 to 18:00</p>
            <p>Saturday 9:00 to 14:00</p>
            <p className="text-slate-700">We do not repair gas appliances.</p>
          </div>
        </div>
        {/* Bottom centre of the background is light, so the line is dark. */}
        <p className="absolute inset-x-0 bottom-4 text-center text-xs font-medium text-navy/80">
          © 2026 Tidewell Appliance Repair
        </p>
      </footer>
    </ChatWidgetProvider>
  );
}
