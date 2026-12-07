import type { Metadata, Viewport } from "next";
import { Barlow, IBM_Plex_Sans_Hebrew } from "next/font/google";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";
import { TooltipProvider } from "@/components/ui/tooltip";

// Barlow: a slightly rounded grotesk drawn after highway and instrument signage, clear at small sizes.
// IBM Plex Sans Hebrew: technical Hebrew forms that sit level with it.
const sans = Barlow({ variable: "--font-sans-latin", subsets: ["latin"], weight: ["400", "500", "600", "700"] });
const hebrew = IBM_Plex_Sans_Hebrew({ variable: "--font-hebrew", subsets: ["hebrew"], weight: ["400", "500", "600", "700"] });

// Absolute base for the share card and canonical links (Vercel sets the production domain at build time).
const SITE = `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL ?? "stormiq-ai.vercel.app"}`;
const TAGLINE = "AI-Powered Weather Risk Intelligence for Smarter Logistics Decisions";
const DESCRIPTION =
  "StormIQ ranks the long-term weather exposure of 40 US distribution hubs, tracks live NWS alerts for the next 72 hours, and explains every score through a bilingual AI agent.";

// The share image and icons come from the file conventions in this folder
// (opengraph-image.png, twitter-image.png, icon.png, apple-icon.png, favicon.ico).
export const metadata: Metadata = {
  metadataBase: new URL(SITE),
  title: { default: `StormIQ | ${TAGLINE}`, template: "%s | StormIQ" },
  description: DESCRIPTION,
  applicationName: "StormIQ",
  keywords: ["weather risk", "logistics", "supply chain", "distribution hubs", "NOAA", "NWS alerts", "AI agent"],
  authors: [{ name: "Yuval Boker" }],
  openGraph: {
    type: "website",
    siteName: "StormIQ",
    title: `StormIQ | ${TAGLINE}`,
    description: DESCRIPTION,
    url: "/",
    locale: "en_US",
    alternateLocale: ["he_IL"],
  },
  twitter: { card: "summary_large_image", title: `StormIQ | ${TAGLINE}`, description: DESCRIPTION },
  formatDetection: { telephone: false },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#0b0d0e" },
    { media: "(prefers-color-scheme: light)", color: "#e6eae9" },
  ],
};

// Applies the saved theme and language before first paint (no flash). Dark ("Night") is the default.
// "tour-fresh" marks a visitor who has not opened the tour yet: the Take a Tour button pulses for them.
const boot = `try{var t=localStorage.getItem("stormiq.theme")||"dark";if(t==="dark")document.documentElement.classList.add("dark");var l=localStorage.getItem("stormiq.lang");if(l==="he"){document.documentElement.lang="he";document.documentElement.dir="rtl"}if(!localStorage.getItem("stormiq.toured"))document.documentElement.classList.add("tour-fresh")}catch(e){document.documentElement.classList.add("dark")}`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" dir="ltr" suppressHydrationWarning className={`${sans.variable} ${hebrew.variable} h-full`}>
      <head>
        <script dangerouslySetInnerHTML={{ __html: boot }} />
      </head>
      <body className="h-full overflow-hidden">
        <TooltipProvider>{children}</TooltipProvider>
      </body>
    </html>
  );
}
