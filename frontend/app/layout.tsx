import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "Tidewell Appliance Repair",
  description: "Home appliance repair in Harlow Bay. Ask a question, check an order or book a visit.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-dvh flex-col">
        {children}
      </body>
    </html>
  );
}
