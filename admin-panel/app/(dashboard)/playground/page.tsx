"use client";

import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Bot, Loader2, Plus, Send, User } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { cn, errorText } from "@/lib/utils";

type SessionOut = {
  conversation_id: number;
  message: string;
  mode: string;
  stage: string;
};

type PlaygroundProduct = {
  id: number;
  title: string;
  price: number;
  category: string;
  image_url: string | null;
  purchase_url: string;
};

type PlaygroundUsage = {
  prompt_tokens: number;
  completion_tokens: number;
  embedding_tokens: number;
  cost_toman: number;
};

type TurnOut = {
  conversation_id: number;
  message: string;
  mode: string;
  stage: string;
  products: PlaygroundProduct[];
  state: Record<string, unknown>;
  usage: PlaygroundUsage;
};

type ChatItem = { role: "user" | "assistant"; text: string; turn?: TurnOut };

const MODE_LABELS: Record<string, string> = { explore: "کاوش", product: "محصول" };
const STAGE_LABELS: Record<string, string> = {
  browsing: "در حال مرور",
  considering: "در حال بررسی",
  ready_to_buy: "آمادهٔ خرید",
};

function stateText(state: Record<string, unknown>, key: string): string | null {
  const value = state?.[key];
  if (value === null || value === undefined || value === "") return null;
  return typeof value === "string" ? value : JSON.stringify(value);
}

function parseSseBlock(raw: string): { event: string; data: unknown } | null {
  let eventName = "message";
  const dataLines: string[] = [];
  for (const line of raw.split("\n")) {
    if (line.startsWith("event:")) eventName = line.slice(6).trim();
    else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
  }
  if (dataLines.length === 0) return null;
  try {
    return { event: eventName, data: JSON.parse(dataLines.join("\n")) as unknown };
  } catch {
    return null;
  }
}

function DebugPanel({ turn }: { turn: TurnOut }) {
  const filters = turn.state?.explore_filters;
  const hasFilters = Boolean(
    filters && typeof filters === "object" && Object.keys(filters as object).length > 0,
  );
  const intent = stateText(turn.state, "intent");
  const objection = stateText(turn.state, "objection");
  const valueDriver = stateText(turn.state, "value_driver");

  return (
    <div className="mt-2 space-y-3 rounded-lg border bg-muted/40 p-3 text-xs" dir="rtl">
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge variant="secondary">حالت: {MODE_LABELS[turn.mode] ?? turn.mode}</Badge>
        <Badge variant="secondary">مرحله: {STAGE_LABELS[turn.stage] ?? turn.stage}</Badge>
        {intent && <Badge variant="outline">نیت: {intent}</Badge>}
        {objection && <Badge variant="outline">اعتراض: {objection}</Badge>}
        {valueDriver && <Badge variant="outline">محرک ارزش: {valueDriver}</Badge>}
      </div>

      {hasFilters && (
        <div>
          <p className="mb-1 font-medium text-muted-foreground">فیلترهای استخراج‌شده</p>
          <pre
            dir="ltr"
            className="overflow-x-auto rounded bg-background p-2 text-[11px] leading-relaxed"
          >
            {JSON.stringify(filters, null, 2)}
          </pre>
        </div>
      )}

      {turn.products.length > 0 && (
        <div>
          <p className="mb-1 font-medium text-muted-foreground">محصولات پیشنهادی</p>
          <div className="flex flex-wrap gap-1.5">
            {turn.products.map((product) => (
              <a
                key={product.id}
                href={product.purchase_url || undefined}
                target="_blank"
                rel="noreferrer"
                className="rounded-md border bg-background px-2 py-1 hover:border-primary"
              >
                {product.title} · {product.price.toLocaleString("fa-IR")} تومان
              </a>
            ))}
          </div>
        </div>
      )}

      <p className="text-muted-foreground">
        مصرف این نوبت: ورودی {turn.usage.prompt_tokens.toLocaleString("fa-IR")} توکن · خروجی{" "}
        {turn.usage.completion_tokens.toLocaleString("fa-IR")} توکن
        {turn.usage.embedding_tokens > 0 &&
          ` · امبدینگ ${turn.usage.embedding_tokens.toLocaleString("fa-IR")} توکن`}{" "}
        · هزینهٔ مدل {turn.usage.cost_toman.toLocaleString("fa-IR")} تومان
      </p>
    </div>
  );
}

export default function PlaygroundPage() {
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [items, setItems] = useState<ChatItem[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [resetting, setResetting] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/proxy/playground/session")
      .then(async (res) => {
        const data = await res.json().catch(() => null);
        if (!res.ok) {
          throw new Error(errorText(data?.detail, "دریافت گفتگوی آزمایشگاه ناموفق بود"));
        }
        return data as SessionOut;
      })
      .then((data) => {
        if (cancelled) return;
        setItems([{ role: "assistant", text: data.message }]);
        setLoadError(null);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setLoadError(
            err instanceof Error && err.message
              ? err.message
              : "دریافت گفتگوی آزمایشگاه ناموفق بود؛ اتصال به سرور را بررسی کنید",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [items, sending]);

  async function retryLoad() {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await fetch("/api/proxy/playground/session");
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(errorText(data?.detail, "دریافت گفتگوی آزمایشگاه ناموفق بود"));
      }
      const session = data as SessionOut;
      setItems([{ role: "assistant", text: session.message }]);
    } catch (err) {
      setLoadError(
        err instanceof Error && err.message
          ? err.message
          : "دریافت گفتگوی آزمایشگاه ناموفق بود؛ اتصال به سرور را بررسی کنید",
      );
    } finally {
      setLoading(false);
    }
  }

  async function send() {
    const text = input.trim();
    if (!text || sending || loading || loadError) return;
    setInput("");
    setItems((previous) => [
      ...previous,
      { role: "user", text },
      { role: "assistant", text: "" },
    ]);
    setSending(true);
    try {
      const res = await fetch("/api/proxy/playground/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
      });
      if (!res.ok || !res.body) {
        const data = await res.json().catch(() => null);
        toast.error(errorText(data?.detail, "ارسال پیام به آزمایشگاه ناموفق بود"));
        setItems((previous) => {
          const next = [...previous];
          const last = next[next.length - 1];
          if (last && last.role === "assistant" && last.text === "") next.pop();
          return next;
        });
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";
      const outcome: { turn: TurnOut | null; error: string | null } = {
        turn: null,
        error: null,
      };
      const appendDelta = (delta: string) => {
        if (!delta) return;
        setItems((previous) => {
          const next = [...previous];
          const last = next[next.length - 1];
          if (last && last.role === "assistant") {
            next[next.length - 1] = { ...last, text: last.text + delta };
          }
          return next;
        });
      };
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let sep = buffer.indexOf("\n\n");
        while (sep !== -1) {
          const rawBlock = buffer.slice(0, sep);
          buffer = buffer.slice(sep + 2);
          const evt = parseSseBlock(rawBlock);
          if (evt) {
            if (evt.event === "delta") {
              const deltaData = evt.data as { text?: unknown } | null;
              appendDelta(typeof deltaData?.text === "string" ? deltaData.text : "");
            } else if (evt.event === "done") {
              outcome.turn = evt.data as TurnOut;
            } else if (evt.event === "error") {
              const errorData = evt.data as { detail?: unknown } | null;
              outcome.error = errorText(errorData?.detail, "خطا در پاسخ‌گویی");
            }
          }
          sep = buffer.indexOf("\n\n");
        }
      }

      if (outcome.turn) {
        const turn = outcome.turn;
        setItems((previous) => {
          const next = [...previous];
          const last = next[next.length - 1];
          if (last && last.role === "assistant") {
            next[next.length - 1] = { role: "assistant", text: turn.message, turn };
          }
          return next;
        });
      } else if (outcome.error) {
        const message = outcome.error;
        setItems((previous) => {
          const next = [...previous];
          const last = next[next.length - 1];
          if (last && last.role === "assistant" && last.text === "") {
            next[next.length - 1] = { role: "assistant", text: message };
          } else {
            next.push({ role: "assistant", text: message });
          }
          return next;
        });
      }
    } catch {
      toast.error("ارتباط با سرور برقرار نشد؛ دوباره تلاش کنید");
      setItems((previous) => {
        const next = [...previous];
        const last = next[next.length - 1];
        if (last && last.role === "assistant" && last.text === "") next.pop();
        return next;
      });
    } finally {
      setSending(false);
    }
  }

  async function reset() {
    if (resetting || sending) return;
    setResetting(true);
    try {
      const res = await fetch("/api/proxy/playground/reset", { method: "POST" });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        toast.error(errorText(data?.detail, "شروع گفتگوی جدید ناموفق بود"));
        return;
      }
      setItems([{ role: "assistant", text: (data as SessionOut).message }]);
    } catch {
      toast.error("ارتباط با سرور برقرار نشد؛ دوباره تلاش کنید");
    } finally {
      setResetting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">آزمایشگاه دستیار</h2>
          <p className="text-sm text-muted-foreground">
            دستیار خودتان را با پیام واقعی تست کنید و ببینید چه فیلترها و محصولاتی استخراج
            می‌شوند. این گفتگوها در گزارش مشتریان نمایش داده نمی‌شوند، اما از سهمیهٔ فروشگاه
            کم می‌شوند.
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => void reset()}
          disabled={resetting || sending || loading || !!loadError}
        >
          {resetting ? <Loader2 className="animate-spin" /> : <Plus className="size-4" />}
          گفتگوی جدید
        </Button>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">گفتگو</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {loading ? (
            <div className="flex justify-center py-10">
              <Loader2 className="size-5 animate-spin" />
            </div>
          ) : loadError ? (
            <div className="space-y-3 rounded-lg border border-destructive/40 bg-destructive/5 p-4 text-sm">
              <p className="text-destructive">{loadError}</p>
              <Button type="button" variant="outline" size="sm" onClick={() => void retryLoad()}>
                تلاش دوباره
              </Button>
            </div>
          ) : (
            <>
              <div className="flex max-h-[60vh] min-h-[280px] flex-col gap-3 overflow-y-auto rounded-lg border bg-muted/20 p-3">
                {items.map((item, index) => (
                  <div
                    key={index}
                    className={cn(
                      "flex max-w-[92%] gap-2",
                      item.role === "user" ? "mr-auto flex-row-reverse" : "ml-auto"
                    )}
                  >
                    <div
                      className={cn(
                        "mt-1 flex size-7 shrink-0 items-center justify-center rounded-full",
                        item.role === "user"
                          ? "bg-primary text-primary-foreground"
                          : "bg-secondary text-secondary-foreground"
                      )}
                    >
                      {item.role === "user" ? (
                        <User className="size-3.5" />
                      ) : (
                        <Bot className="size-3.5" />
                      )}
                    </div>
                    <div
                      className={cn(
                        "min-w-0 space-y-1 rounded-xl px-3 py-2 text-sm leading-relaxed",
                        item.role === "user"
                          ? "bg-primary text-primary-foreground"
                          : "border bg-background"
                      )}
                    >
                      <p className="whitespace-pre-wrap break-words">{item.text}</p>
                      {item.turn && <DebugPanel turn={item.turn} />}
                    </div>
                  </div>
                ))}
                {sending && (
                  <div className="ml-auto flex items-center gap-2 text-xs text-muted-foreground">
                    <Loader2 className="size-3.5 animate-spin" />
                    دستیار در حال پاسخ است...
                  </div>
                )}
                <div ref={bottomRef} />
              </div>

              <form
                className="flex items-end gap-2"
                onSubmit={(event) => {
                  event.preventDefault();
                  void send();
                }}
              >
                <textarea
                  value={input}
                  onChange={(event) => setInput(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault();
                      void send();
                    }
                  }}
                  rows={2}
                  maxLength={1500}
                  disabled={sending}
                  aria-label="پیام آزمایشی"
                  placeholder="پیام خود را بنویسید... (Enter برای ارسال، Shift+Enter برای خط جدید)"
                  className="min-h-11 flex-1 resize-none rounded-lg border bg-background px-3 py-2 text-sm outline-none focus:border-primary disabled:opacity-60"
                />
                <Button type="submit" disabled={sending || !input.trim()}>
                  {sending ? <Loader2 className="animate-spin" /> : <Send className="size-4" />}
                  ارسال
                </Button>
              </form>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
