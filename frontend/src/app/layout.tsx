import type { Metadata, Viewport } from "next";
import { IBM_Plex_Sans_Hebrew, Instrument_Sans } from "next/font/google";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";
import { TooltipProvider } from "@/components/ui/tooltip";

// Instrument Sans: a tight, instrument-panel grotesk for Latin text and figures.
// IBM Plex Sans Hebrew: technical Hebrew forms that sit level with it.
const sans = Instrument_Sans({ variable: "--font-sans-latin", subsets: ["latin"], axes: ["wdth"] });
const hebrew = IBM_Plex_Sans_Hebrew({ variable: "--font-hebrew", subsets: ["hebrew"], weight: ["400", "500", "600", "700"] });

export const metadata: Metadata = {
  title: "StormIQ",
  description: "Weather risk intelligence for 40 distribution hubs",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#060912" },
    { media: "(prefers-color-scheme: light)", color: "#f3f5fa" },
  ],
};

// Applies the saved theme and language before first paint (no flash). Dark ("Night") is the default.
const boot = `try{var t=localStorage.getItem("stormiq.theme")||"dark";if(t==="dark")document.documentElement.classList.add("dark");var l=localStorage.getItem("stormiq.lang");if(l==="he"){document.documentElement.lang="he";document.documentElement.dir="rtl"}}catch(e){document.documentElement.classList.add("dark")}`;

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
