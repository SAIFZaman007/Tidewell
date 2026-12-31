"use client";

import Image from "next/image";
import { type FormEvent, type KeyboardEvent, useCallback, useEffect, useRef, useState } from "react";
import { RichText } from "./rich-text";

/**
 * The customer chat, shown inside the floating panel (see chat-widget.tsx).
 *
 * - Replies stream in (POST /api/chat/stream): the answer appears as it is written, with a
 *   short progress line while the assistant checks an order or looks for visit times.
 * - When the office takes over, their replies arrive by polling
 *   (GET /api/chat/{id}/messages) and are labelled "Tidewell team".
 * - The conversation id is kept in this browser, so a page reload restores the chat.
 */

type Role = "user" | "assistant" | "staff";
type Message = { key: string; id?: number; role: Role; content: string };
type ServerMessage = { id: number; role: Role; content: string };
type Streaming = { text: string; status: string };

const STORAGE_KEY = "tidewell-chat-id";
const GREETING: Message = {
  key: "greeting",
  role: "assistant",
  content: "Hi! I can answer questions, check your order or book a visit. How can I help?",
};
const SUGGESTIONS = ["How much is a visit?", "Where is my order?", "I want to book a repair"];
const POLL_OPEN_MS = 4_000; // panel open: office replies show up quickly
const POLL_CLOSED_MS = 15_000; // panel closed: enough for the unread badge
const MAX_INPUT_HEIGHT = 112; // px: four lines of text

// Browser storage can be unavailable (private mode, blocked storage): never fail on it.
const storage = {
  get: () => {
    try {
      return localStorage.getItem(STORAGE_KEY);
    } catch {
      return null;
    }
  },
  set: (value: string | null) => {
    try {
      if (value) localStorage.setItem(STORAGE_KEY, value);
      else localStorage.removeItem(STORAGE_KEY);
    } catch {
      /* not available */
    }
  },
};

let counter = 0;
const nextKey = () => `m${++counter}`;

/** Reads server-sent events from a fetch response and calls `onEvent` for each one. */
async function readEvents(
  response: Response,
  onEvent: (event: string, data: Record<string, any>) => void,
) {
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    let end: number;
    while ((end = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      const event = /^event: (.*)$/m.exec(block)?.[1];
      const data = /^data: (.*)$/m.exec(block)?.[1];
      if (event && data) onEvent(event, JSON.parse(data));
    }
    if (done) return;
  }
}

export function Chat({
  active = true,
  onClose,
  onUnread,
}: {
  /** The panel is open: focus the input and poll more often. */
  active?: boolean;
  onClose?: () => void;
  /** Called with the number of office replies that arrived while the panel was closed. */
  onUnread?: (count: number) => void;
}) {
  const [messages, setMessages] = useState<Message[]>([GREETING]);
  const [streaming, setStreaming] = useState<Streaming | null>(null);
  const [withStaff, setWithStaff] = useState(false);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const conversationId = useRef<string | null>(null);
  const lastId = useRef(0);
  const busy = streaming !== null;
  const log = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  /** Adds messages from the server, skipping any already on screen. */
  const addFromServer = useCallback((rows: ServerMessage[]) => {
    if (!rows.length) return;
    lastId.current = Math.max(lastId.current, ...rows.map((row) => row.id));
    setMessages((all) => {
      const known = new Set(all.map((m) => m.id));
      const fresh = rows.filter((row) => !known.has(row.id));
      return [...all, ...fresh.map((row) => ({ ...row, key: `s${row.id}` }))];
    });
  }, []);

  /** Forget the conversation and start over. */
  const reset = useCallback(() => {
    conversationId.current = null;
    lastId.current = 0;
    storage.set(null);
    setMessages([GREETING]);
    setWithStaff(false);
    setError("");
  }, []);

  // Restore the conversation saved in this browser.
  useEffect(() => {
    const saved = storage.get();
    if (!saved) return;
    fetch(`/api/chat/${saved}/messages`)
      .then(async (response) => {
        if (!response.ok) return storage.set(null); // expired or unknown: start fresh
        const data: { messages: ServerMessage[]; with_staff: boolean } = await response.json();
        conversationId.current = saved;
        addFromServer(data.messages);
        setWithStaff(data.with_staff);
      })
      .catch(() => {});
  }, [addFromServer]);

  // Poll for office replies. The customer's own messages are already on screen, so only
  // the other side's messages are added.
  useEffect(() => {
    const timer = setInterval(
      async () => {
        if (!conversationId.current || busy) return;
        try {
          const response = await fetch(
            `/api/chat/${conversationId.current}/messages?after=${lastId.current}`,
          );
          if (!response.ok) return;
          const data: { messages: ServerMessage[]; with_staff: boolean } = await response.json();
          const replies = data.messages.filter((m) => m.role !== "user");
          if (data.messages.length) {
            lastId.current = Math.max(lastId.current, ...data.messages.map((m) => m.id));
          }
          addFromServer(replies);
          setWithStaff(data.with_staff);
          const fromStaff = replies.filter((m) => m.role === "staff").length;
          if (!active && fromStaff) onUnread?.(fromStaff);
        } catch {
          /* offline for a moment: try again on the next tick */
        }
      },
      active ? POLL_OPEN_MS : POLL_CLOSED_MS,
    );
    return () => clearInterval(timer);
  }, [active, busy, addFromServer, onUnread]);

  // Focus the message box when the panel opens.
  useEffect(() => {
    if (active) input.current?.focus();
  }, [active]);

  // Keep the newest message in view (scrolls the message list, never the page).
  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight, behavior: "smooth" });
  }, [messages, streaming]);

  // Grow the message box with its text, up to four lines; the scroll bar appears only
  // past that. It is measured only while visible: the panel starts hidden, and a hidden
  // box measures 0 px, which squashed it and showed scroll arrows.
  useEffect(() => {
    const box = input.current;
    if (!box || !box.getClientRects().length) return;
    box.style.height = "auto";
    const height = Math.min(box.scrollHeight, MAX_INPUT_HEIGHT);
    box.style.height = `${height}px`;
    box.style.overflowY = box.scrollHeight > MAX_INPUT_HEIGHT ? "auto" : "hidden";
  }, [draft, active]);

  async function send(text: string) {
    const message = text.trim();
    if (!message || busy) return;
    setError("");
    setDraft("");
    setMessages((all) => [...all, { key: nextKey(), role: "user", content: message }]);
    setStreaming({ text: "", status: "" });
    try {
      const response = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, conversation_id: conversationId.current }),
      });
      if (response.status === 404) {
        reset();
        throw new Error("This chat has expired. Please send your message again.");
      }
      if (!response.ok) {
        const known = response.status === 429 ? (await response.json()).detail : null;
        throw new Error(known ?? "Something went wrong. Please try again or call us.");
      }
      await readEvents(response, (event, data) => {
        if (event === "start") {
          conversationId.current = data.conversation_id;
          storage.set(data.conversation_id);
        } else if (event === "status") {
          setStreaming((s) => s && { ...s, status: data.text });
        } else if (event === "delta") {
          setStreaming((s) => s && { text: s.text + data.text, status: "" });
        } else if (event === "done") {
          if (data.reply !== null) {
            setMessages((all) => [
              ...all,
              { key: nextKey(), id: data.last_id, role: "assistant", content: data.reply },
            ]);
          }
          lastId.current = Math.max(lastId.current, data.last_id ?? 0);
          setWithStaff(data.with_staff);
        } else if (event === "error") {
          throw new Error(data.detail);
        }
      });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Network problem. Please try again.");
    } finally {
      setStreaming(null);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void send(draft);
  }

  // Enter sends; Shift+Enter starts a new line.
  function onKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void send(draft);
    }
  }

  return (
    <section aria-label="Chat with Tidewell" className="flex h-full flex-col bg-slate-50">
      <header className="flex items-center gap-3 bg-gradient-to-r from-navy to-brand-dark px-4 py-3 text-white">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-white">
          <Image src="/chatbot-icon.png" alt="" width={32} height={32} className="h-8 w-8" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="leading-tight font-semibold">Ask Tidewell</h2>
          <p className="flex items-center gap-1.5 text-xs text-mist">
            <span
              aria-hidden
              className={`h-2 w-2 rounded-full ${withStaff ? "bg-amber-300" : "bg-emerald-400"}`}
            />
            {withStaff ? "You're chatting with our office team" : "AI assistant"}
          </p>
        </div>
        <button
          type="button"
          onClick={reset}
          disabled={busy}
          aria-label="Start a new chat"
          title="New chat"
          className="grid h-9 w-9 place-items-center rounded-full hover:bg-white/15 disabled:opacity-40"
        >
          <svg viewBox="0 0 24 24" aria-hidden className="h-5 w-5 fill-none stroke-current stroke-2">
            <path
              d="M4 12a8 8 0 0 1 13.7-5.7L20 8M20 4v4h-4M20 12a8 8 0 0 1-13.7 5.7L4 16M4 20v-4h4"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </button>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close chat"
            className="grid h-9 w-9 place-items-center rounded-full hover:bg-white/15"
          >
            <svg viewBox="0 0 20 20" aria-hidden className="h-5 w-5 stroke-current" fill="none">
              <path d="M5 5l10 10M15 5 5 15" strokeWidth="2" strokeLinecap="round" />
            </svg>
          </button>
        )}
      </header>

      {withStaff && (
        <p className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900">
          A member of our office team is replying in this chat.
        </p>
      )}

      <div
        ref={log}
        role="log"
        aria-live="polite"
        className="flex-1 space-y-4 overflow-y-auto px-4 py-5 text-[0.95rem] leading-relaxed"
      >
        {messages.map((message) => (
          <Bubble key={message.key} role={message.role} content={message.content} />
        ))}

        {streaming &&
          (streaming.text ? (
            <Bubble role="assistant" content={streaming.text} />
          ) : (
            <div className="flex items-center gap-3 pl-11 text-sm text-slate-500">
              <TypingDots />
              {streaming.status && <span>{streaming.status}…</span>}
            </div>
          ))}

        {messages.length === 1 && !busy && (
          <div className="flex flex-wrap gap-2 pl-11">
            {SUGGESTIONS.map((text) => (
              <button
                key={text}
                type="button"
                onClick={() => void send(text)}
                className="rounded-full border border-brand/40 bg-white px-3 py-1.5 text-sm text-brand-dark shadow-sm transition hover:border-brand hover:bg-brand/5"
              >
                {text}
              </button>
            ))}
          </div>
        )}
      </div>

      {error && (
        <p role="alert" className="bg-red-50 px-4 py-2 text-sm text-red-800">
          {error}
        </p>
      )}

      <form onSubmit={submit} className="border-t border-mist bg-white p-3">
        <div className="flex items-end gap-2 rounded-2xl border border-mist bg-white p-1.5 focus-within:border-brand focus-within:ring-2 focus-within:ring-brand/20">
          <textarea
            ref={input}
            rows={1}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKey}
            maxLength={1000}
            aria-label="Your message"
            placeholder="Type your message…"
            // One line is 40 px (8 + 24 + 8), the same as the send button, so the
            // placeholder sits in the middle of the box.
            className="block h-10 min-w-0 flex-1 resize-none overflow-y-hidden bg-transparent px-2 py-2 leading-6 outline-none"
          />
          <button
            type="submit"
            disabled={busy || !draft.trim()}
            aria-label="Send message"
            className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-brand-dark text-white transition hover:bg-navy disabled:bg-mist"
          >
            <svg viewBox="0 0 24 24" aria-hidden className="h-5 w-5 fill-current">
              <path d="M3.4 20.4 21 12 3.4 3.6 3.3 10l12.7 2-12.7 2z" />
            </svg>
          </button>
        </div>
        <p className="mt-2 text-center text-[0.7rem] text-slate-500">
          AI assistant. Our office takes over when needed. Smell gas? Leave and call 911.
        </p>
      </form>
    </section>
  );
}

/** One message. The customer on the right; the assistant and office team on the left. */
function Bubble({ role, content }: { role: Role; content: string }) {
  if (role === "user") {
    return (
      <div className="flex justify-end">
        <p className="max-w-[85%] rounded-2xl rounded-br-md bg-brand-dark px-4 py-2.5 break-words whitespace-pre-wrap text-white shadow-sm">
          {content}
        </p>
      </div>
    );
  }
  const staff = role === "staff";
  return (
    <div className="flex items-end gap-2">
      <span
        aria-hidden
        className={`grid h-9 w-9 shrink-0 place-items-center rounded-full ${
          staff ? "bg-amber-100 text-xs font-bold text-amber-900" : "bg-white shadow-sm ring-1 ring-mist"
        }`}
      >
        {staff ? (
          "TW"
        ) : (
          <Image src="/chatbot-icon.png" alt="" width={28} height={28} className="h-7 w-7" />
        )}
      </span>
      <div className="max-w-[85%] min-w-0">
        <p className="mb-1 text-xs font-medium text-slate-500">
          {staff ? "Tidewell team" : "Tidewell assistant"}
        </p>
        <div
          className={`rounded-2xl rounded-bl-md px-4 py-2.5 text-navy shadow-sm ${
            staff ? "border border-amber-200 bg-amber-50" : "border border-mist bg-white"
          }`}
        >
          <RichText text={content} />
        </div>
      </div>
    </div>
  );
}

/** Three bouncing dots while the assistant works. */
function TypingDots() {
  return (
    <span
      role="status"
      aria-label="The assistant is typing"
      className="flex items-center gap-1 rounded-2xl border border-mist bg-white px-3 py-3 shadow-sm"
    >
      {[0, 150, 300].map((delay) => (
        <span
          key={delay}
          className="h-2 w-2 animate-bounce rounded-full bg-brand"
          style={{ animationDelay: `${delay}ms` }}
        />
      ))}
    </span>
  );
}
