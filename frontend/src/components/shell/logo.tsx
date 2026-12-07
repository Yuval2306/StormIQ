import Image from "next/image";
import { cn } from "@/lib/utils";

/** The StormIQ wordmark: dark ink on the Day theme, light ink on Night (the `dark` class on <html>). */
export function Logo({ className, priority = false }: { className?: string; priority?: boolean }) {
  return (
    <span className={cn("inline-flex shrink-0", className)} dir="ltr">
      <Image src="/brand/stormiq-logo-light.png" alt="StormIQ" width={629} height={160} priority={priority} className="h-full w-auto dark:hidden" />
      <Image src="/brand/stormiq-logo-dark.png" alt="StormIQ" width={629} height={160} priority={priority} className="hidden h-full w-auto dark:block" />
    </span>
  );
}
