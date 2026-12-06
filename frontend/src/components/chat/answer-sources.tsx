"use client";

import { DatabaseIcon, DownloadIcon, ExternalLinkIcon, TableIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import {
  Trace,
  TraceCollapsible,
  TraceCollapsibleContent,
  TraceCollapsibleTrigger,
  TraceIcon,
  TraceLine,
  TraceTitle,
} from "@/components/ui/trace";
import { dict } from "@/lib/i18n";
import { useStore } from "@/lib/store";
import type { Evidence, Source } from "@/lib/types";

const MAX_RECORDS = 6;

/** Datasets and the exact records behind an answer, each with its official link. */
export function AnswerSources({ sources }: { sources: Source[] }) {
  const lang = useStore((s) => s.lang);
  const t = dict[lang];
  if (!sources.length) return null;
  return (
    <Trace>
      <TraceCollapsible>
        <TraceCollapsibleTrigger>
          <TraceLine>
            <TraceIcon>
              <DatabaseIcon />
            </TraceIcon>
            <TraceTitle>{t.sourcesCount(sources.length)}</TraceTitle>
          </TraceLine>
        </TraceCollapsibleTrigger>
        <TraceCollapsibleContent>
          <ul className="flex flex-col gap-3 text-[13px]">
            {sources.map((s) => (
              <li key={s.name} className="flex flex-col gap-1">
                <a href={s.url} target="_blank" rel="noreferrer" className="inline-flex w-fit items-center gap-1 font-medium text-foreground hover:underline">
                  {s.name}
                  <ExternalLinkIcon className="size-3 opacity-60" />
                </a>
                <span className="text-xs">{s.period}</span>
                {s.records && s.records.length > 0 && <Records records={s.records} more={t.moreRecords} />}
              </li>
            ))}
          </ul>
        </TraceCollapsibleContent>
      </TraceCollapsible>
    </Trace>
  );
}

function Records({ records, more }: { records: NonNullable<Source["records"]>; more: (n: number) => string }) {
  const shown = records.slice(0, MAX_RECORDS);
  return (
    <ul className="flex flex-col gap-0.5 text-xs">
      {shown.map((r) => (
        <li key={r.label + r.url}>
          <a href={r.url} target="_blank" rel="noreferrer" className="hover:text-foreground hover:underline" dir="auto">
            {r.label}
          </a>
        </li>
      ))}
      {records.length > MAX_RECORDS && <li className="opacity-70">{more(records.length - MAX_RECORDS)}</li>}
    </ul>
  );
}

type Row = [string, string];

/** Flatten a tool result into readable "path: value" rows (sources and bookkeeping left out). */
function flatten(value: unknown, path = "", out: Row[] = [], depth = 0): Row[] {
  if (out.length > 400) return out;
  if (value === null || value === undefined) {
    out.push([path, "—"]);
  } else if (Array.isArray(value)) {
    if (!value.length) out.push([path, "[]"]);
    value.slice(0, 60).forEach((v, i) => flatten(v, `${path}[${i + 1}]`, out, depth + 1));
    if (value.length > 60) out.push([`${path}[…]`, `${value.length - 60} more in the JSON download`]);
  } else if (typeof value === "object") {
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
      if (depth === 0 && (k === "sources" || k === "methodology_version" || k === "web_sources")) continue;
      flatten(v, path ? `${path}.${k}` : k, out, depth + 1);
    }
  } else {
    out.push([path, String(value)]);
  }
  return out;
}

function download(evidence: Evidence[]) {
  const blob = new Blob([JSON.stringify(evidence, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `stormiq-answer-data-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-")}.json`;
  a.click();
  URL.revokeObjectURL(url);
}

/** Every value the tools returned for this answer, plus a JSON download. */
export function ViewDataButton({ evidence }: { evidence: Evidence[] }) {
  const lang = useStore((s) => s.lang);
  const t = dict[lang];
  if (!evidence.length) return null;
  return (
    <Sheet>
      <SheetTrigger
        render={
          <button className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 transition-colors hover:bg-muted hover:text-foreground" />
        }
      >
        <TableIcon className="size-3.5" />
        {t.viewData}
      </SheetTrigger>
      <SheetContent side={lang === "he" ? "left" : "right"} className="w-full sm:max-w-xl">
        <SheetHeader>
          <SheetTitle>{t.dataTitle}</SheetTitle>
          <SheetDescription>{t.dataDesc}</SheetDescription>
        </SheetHeader>
        <div className="flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto px-4">
          {evidence.map((ev) => (
            <section key={ev.id} className="flex flex-col gap-2">
              <h4 className="text-sm font-semibold">{ev.tool}</h4>
              <p className="text-xs break-all text-muted-foreground" dir="ltr">
                {t.asked}: {JSON.stringify(ev.input)}
              </p>
              <dl className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-x-4 gap-y-1 text-xs" dir="ltr">
                {flatten(ev.data).map(([k, v], i) => (
                  <div key={i} className="contents">
                    <dt className="truncate text-muted-foreground" title={k}>{k}</dt>
                    <dd className="num break-words">{v}</dd>
                  </div>
                ))}
              </dl>
            </section>
          ))}
        </div>
        <SheetFooter>
          <Button variant="outline" onClick={() => download(evidence)}>
            <DownloadIcon data-icon="inline-start" />
            {t.downloadJson}
          </Button>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  );
}
