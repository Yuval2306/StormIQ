import type { MetadataRoute } from "next";

// Only the sign-in page is public. The dashboard ("/") carries a noindex tag and redirects signed-out
// visitors, and the data API is closed to crawlers. "/" stays crawlable so link previews (WhatsApp,
// LinkedIn) can follow it to the sign-in page and read its share card.
export default function robots(): MetadataRoute.Robots {
  return {
    rules: [{ userAgent: "*", allow: "/", disallow: "/api/" }],
  };
}
