import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/500.css";
import "@fontsource/ibm-plex-sans/600.css";
import "@fontsource/ibm-plex-mono/400.css";
import "./globals.css";

import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: { default: "API Revenant", template: "%s · API Revenant" },
  description:
    "Reconstruct a discontinued API from the evidence it left behind, and keep unchanged " +
    "clients working against its replacement.",
};

export const viewport: Viewport = { themeColor: "#0d0f13" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
