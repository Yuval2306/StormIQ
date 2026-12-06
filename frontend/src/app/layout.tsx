import type { Metadata, Viewport } from "next";
import { Geist, Noto_Sans_Hebrew } from "next/font/google";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";
import { TooltipProvider } from "@/components/ui/tooltip";

const geist = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const hebrew = Noto_Sans_Hebrew({ variable: "--font-hebrew", subsets: ["hebrew"] });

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
    <html lang="en" dir="ltr" suppressHydrationWarning className={`${geist.variable} ${hebrew.variable} h-full`}>
      <head>
        <script dangerouslySetInnerHTML={{ __html: boot }} />
      </head>
      <body className="h-full overflow-hidden">
        <TooltipProvider>{children}</TooltipProvider>
      </body>
    </html>
  );
}
