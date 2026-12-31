"use client";

import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { api, type ConversationDetail, label, type Message, when } from "./api";
import { RichText } from "./rich-text";
import { Badge, PRIMARY_BUTTON } from "./views";

/**
 * One conversation in a side drawer: the full transcript, why it was handed off, and a
 * reply box. Writing here puts staff in the customer's chat (the assistant pauses);
 * "Resolve and hand back" gives the chat back to the assistant.
 * Refreshes every 4 seconds while open, so new customer messages appear.
 */

const REFRESH_MS = 4_000;
const WHO: Record<Message["role"], string> = {
  user: "Customer",
  assistant: "Assistant",
  staff: "Office staff",
};

export function ConversationDrawer({
  id,
  onClose,
  onChanged,
}: {
  id: string;
  onClose: () => void;
  /** Called after a reply or resolve, so the lists behind the drawer refresh. */
  onChanged: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [failed, setFailed] = useState(false);
  const [reply, setReply] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setDetail(await api<ConversationDetail>(`/admin/conversations/${encodeURIComponent(id)}`));
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [id]);

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal();
    const first = setTimeout(load, 0);
    const timer = setInterval(load, REFRESH_MS);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [load]);

  // Newest message in view.
  const count = detail?.messages.length ?? 0;
  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight });
  }, [count]);

  async function send(event: FormEvent) {
    event.preventDefault();
    if (!reply.trim()) return;
    setSending(true);
    setError("");
    try {
      await api(`/admin/conversations/${encodeURIComponent(id)}/messages`, {
        method: "POST",
        body: JSON.stringify({ content: reply.trim() }),
      });
      setReply("");
      await load();
      onChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not send.");
    } finally {
      setSending(false);
    }
  }

  async function resolve() {
    setError("");
    try {
      await api(`/admin/conversations/${encodeURIComponent(id)}/resolve`, { method: "POST" });
      await load();
      onChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not resolve.");
    }
  }

  const open = detail?.handoffs.filter((h) => !h.resolved) ?? [];

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      aria-label="Conversation"
      className="ml-auto h-dvh max-h-dvh w-full max-w-xl bg-white p-0 shadow-2xl backdrop:bg-navy/50 sm:rounded-l-2xl"
    >
      <div className="flex h-full flex-col">
        <header className="flex items-start justify-between gap-4 border-b border-slate-200 px-5 py-4">
          <div>
            <h2 className="text-lg font-semibold text-navy">Conversation</h2>
            <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
              {detail?.with_staff ? (
                <Badge tone="amber">You are in this chat</Badge>
              ) : open.length ? (
                <Badge tone="red">Needs staff</Badge>
              ) : (
                <Badge tone="green">Assistant</Badge>
              )}
              <span className="font-mono">{id.slice(0, 8)}</span>
            </div>
          </div>
          <form method="dialog">
            <button
              aria-label="Close"
              className="grid h-9 w-9 place-items-center rounded-full text-slate-500 hover:bg-slate-100"
            >
              <svg viewBox="0 0 20 20" aria-hidden className="h-5 w-5 stroke-current" fill="none">
                <path d="M5 5l10 10M15 5 5 15" strokeWidth="2" strokeLinecap="round" />
              </svg>
            </button>
          </form>
        </header>

        {open.length > 0 && (
          <div className="space-y-2 border-b border-red-100 bg-red-50/60 px-5 py-3">
            {open.map((handoff) => (
              <div key={handoff.id} className="text-sm">
                <p className="font-semibold text-red-900">
                  {handoff.category === "staff_joined"
                    ? handoff.reason
                    : `${label(handoff.category)}: ${handoff.reason}`}
                </p>
                <p className="text-red-900/80">{handoff.summary}</p>
                {handoff.contact && <p className="text-red-900/80">Contact: {handoff.contact}</p>}
              </div>
            ))}
          </div>
        )}

        <div ref={log} className="flex-1 space-y-4 overflow-y-auto bg-slate-50 px-5 py-5 text-sm">
          {failed && <p role="alert">Could not load the conversation.</p>}
          {!failed && !detail && <p className="text-slate-500">Loading…</p>}
          {detail?.messages.map((message) => {
            const ours = message.role !== "user";
            return (
              <div key={message.id} className={`flex ${ours ? "justify-end" : ""}`}>
                <div className="max-w-[85%]">
                  <p className={`mb-1 text-xs text-slate-500 ${ours ? "text-right" : ""}`}>
                    {WHO[message.role]} · {when(message.created_at, { dateStyle: undefined })}
                  </p>
                  <div
                    className={`rounded-2xl px-4 py-2.5 shadow-sm ${
                      message.role === "user"
                        ? "rounded-tl-md border border-slate-200 bg-white text-navy"
                        : message.role === "staff"
                          ? "rounded-tr-md bg-amber-100 text-amber-950"
                          : "rounded-tr-md bg-brand-dark text-white"
                    }`}
                  >
                    <RichText text={message.content} />
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        <form onSubmit={send} className="space-y-3 border-t border-slate-200 px-5 py-4">
          <label className="block text-sm font-medium text-navy" htmlFor="staff-reply">
            Reply to the customer
          </label>
          <textarea
            id="staff-reply"
            rows={3}
            maxLength={2000}
            value={reply}
            onChange={(event) => setReply(event.target.value)}
            placeholder="Your message appears in the customer's chat as 'Tidewell team'."
            className="w-full resize-none rounded-xl border border-slate-200 px-3 py-2 text-sm outline-none focus:border-brand focus:ring-2 focus:ring-brand/20"
          />
          {error && (
            <p role="alert" className="text-sm text-red-700">
              {error}
            </p>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-slate-500">The assistant pauses while you are in the chat.</p>
            <div className="flex gap-2">
              {open.length > 0 && (
                <button
                  type="button"
                  onClick={resolve}
                  className="rounded-lg px-3 py-1.5 text-sm font-semibold text-brand-dark ring-1 ring-slate-200 hover:bg-slate-50"
                >
                  Resolve and hand back
                </button>
              )}
              <button type="submit" disabled={sending || !reply.trim()} className={PRIMARY_BUTTON}>
                {sending ? "Sending…" : "Send"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </dialog>
  );
}
