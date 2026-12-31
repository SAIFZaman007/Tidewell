"use client";

import Image from "next/image";
import { type FormEvent, type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import {
  api,
  type Booking,
  type Conversation,
  type Handoff,
  type Refund,
  Unauthorized,
  type User,
} from "./api";
import { ConversationDrawer } from "./conversation-drawer";
import { ACTION_CLASS, ErrorScreen, RetryIcon } from "./error-screen";
import {
  BookingTable,
  CARD,
  ConversationTable,
  HandoffList,
  RefundTable,
  Stats,
} from "./views";

/**
 * The admin dashboard for the office: sign-in, then handoffs, conversations, bookings and
 * refunds. Data refreshes every 20 seconds and after every action.
 */

type Data = {
  handoffs: Handoff[];
  conversations: Conversation[];
  bookings: Booking[];
  refunds: Refund[];
};
type Tab = keyof Data;
type HandoffFilter = "open" | "resolved" | "all";

const REFRESH_MS = 20_000;
const TABS: { id: Tab; title: string; hint: string; icon: ReactNode }[] = [
  {
    id: "handoffs",
    title: "Handoffs",
    hint: "Everything the assistant passed to a person, with the reason.",
    icon: <path d="M4 5h16v11H9l-5 4zM9 10h6" />,
  },
  {
    id: "conversations",
    title: "Conversations",
    hint: "Every chat with its full transcript. Open one to reply to the customer.",
    icon: <path d="M3 6h13v8H8l-5 4zM8 17h8l5 4V9h-2" />,
  },
  {
    id: "bookings",
    title: "Bookings",
    hint: "Visits the assistant booked.",
    icon: <path d="M4 6h16v14H4zM4 10h16M8 3v4M16 3v4" />,
  },
  {
    id: "refunds",
    title: "Refunds",
    hint: "Refunds up to $150 are approved by the assistant; larger ones wait for you.",
    icon: <path d="M3 7h18v10H3zM3 11h18M7 15h3" />,
  },
];

function Icon({ children }: { children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      aria-hidden
      className="h-5 w-5 shrink-0 fill-none stroke-current stroke-2 [stroke-linecap:round] [stroke-linejoin:round]"
    >
      {children}
    </svg>
  );
}

export default function Dashboard() {
  const [data, setData] = useState<Data | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [signedOut, setSignedOut] = useState(false);
  const [unreachable, setUnreachable] = useState(false);
  const [tab, setTab] = useState<Tab>("handoffs");
  const [filter, setFilter] = useState<HandoffFilter>("open");
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [signingIn, setSigningIn] = useState(false);
  const [updated, setUpdated] = useState<Date | null>(null);

  const load = useCallback(async () => {
    try {
      const [me, handoffs, conversations, bookings, refunds] = await Promise.all([
        api<User>("/auth/me"),
        api<Handoff[]>("/admin/handoffs"),
        api<Conversation[]>("/admin/conversations"),
        api<Booking[]>("/admin/bookings"),
        api<Refund[]>("/admin/refunds"),
      ]);
      setUser(me);
      setData({ handoffs, conversations, bookings, refunds });
      setSignedOut(false);
      setUnreachable(false);
      setUpdated(new Date());
    } catch (cause) {
      if (cause instanceof Unauthorized) setSignedOut(true);
      else setUnreachable(true);
    }
  }, []);

  // Load on open, then keep refreshing in the background.
  useEffect(() => {
    const first = setTimeout(load, 0);
    const timer = setInterval(load, REFRESH_MS);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [load]);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = Object.fromEntries(new FormData(event.currentTarget));
    setSigningIn(true);
    setError("");
    try {
      await api<User>("/auth/login", { method: "POST", body: JSON.stringify(form) });
      await load();
    } catch {
      setError("Sign in failed. Check the username and password.");
    } finally {
      setSigningIn(false);
    }
  }

  async function logout() {
    await api("/auth/logout", { method: "POST" });
    setData(null);
    setUser(null);
    setOpen(null);
    setSignedOut(true);
  }

  /** Runs an action, shows its error if it fails, then refreshes the lists. */
  async function act(action: () => Promise<unknown>) {
    setError("");
    try {
      await action();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The action failed.");
    }
    await load();
  }

  const resolveHandoff = (handoff: Handoff) =>
    act(() => api(`/admin/handoffs/${handoff.id}/resolve`, { method: "POST" }));

  const decideRefund = (refund: Refund, approve: boolean) => {
    const verb = approve ? "Approve" : "Decline";
    if (!window.confirm(`${verb} the $${refund.amount} refund for ${refund.order_id}?`)) return;
    return act(() =>
      api(`/admin/refunds/${refund.id}/decision`, {
        method: "POST",
        body: JSON.stringify({ approve }),
      }),
    );
  };

  // Search across the visible list; handoffs also filter by open or resolved.
  const visible = useMemo(() => {
    if (!data) return null;
    const term = search.trim().toLowerCase();
    const match = (...fields: (string | null | undefined)[]) =>
      !term || fields.some((field) => field?.toLowerCase().includes(term));
    return {
      handoffs: data.handoffs.filter(
        (h) =>
          (filter === "all" || (filter === "open") === !h.resolved) &&
          match(h.reason, h.summary, h.category, h.contact),
      ),
      conversations: data.conversations.filter((c) => match(c.first_message, c.reason, c.status)),
      bookings: data.bookings.filter((b) =>
        match(b.customer_name, b.phone, b.address, b.neighbourhood, b.brand, b.appliance, b.fault, `bk-${b.id}`),
      ),
      refunds: data.refunds.filter((r) => match(r.order_id, r.reason, r.status)),
    };
  }, [data, search, filter]);

  if (signedOut) {
    return (
      <main className="grid min-h-dvh place-items-center bg-gradient-to-br from-slate-50 via-white to-mist/50 p-4">
        <form onSubmit={login} className={`${CARD} w-full max-w-sm space-y-5 p-8 shadow-xl`}>
          <div className="text-center">
            <Image
              src="/logo-navbar.png"
              alt="Tidewell"
              width={220}
              height={77}
              className="mx-auto h-14 w-auto"
              priority
            />
            <h1 className="mt-5 text-xl font-semibold text-navy">Sign in to Tidewell Admin</h1>
            <p className="mt-1 text-sm text-slate-500">Handoffs, conversations, bookings and refunds.</p>
          </div>
          {(["username", "password"] as const).map((name) => (
            <label key={name} className="block text-sm font-medium text-navy capitalize">
              {name}
              <input
                name={name}
                type={name === "password" ? "password" : "text"}
                autoComplete={name === "password" ? "current-password" : "username"}
                required
                className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2.5 outline-none focus:border-brand focus:ring-2 focus:ring-brand/20"
              />
            </label>
          ))}
          {error && (
            <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </p>
          )}
          <button
            disabled={signingIn}
            className="w-full rounded-lg bg-brand-dark py-2.5 font-semibold text-white transition hover:bg-navy disabled:opacity-60"
          >
            {signingIn ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </main>
    );
  }

  // The backend cannot be reached and nothing is loaded yet: the designed 500 screen.
  if (!data && unreachable) {
    return (
      <ErrorScreen
        code="500"
        title="Server Unavailable"
        message="We can't reach the Tidewell server right now. Make sure the backend is running, then try again."
        action={
          <button type="button" onClick={load} className={ACTION_CLASS}>
            <RetryIcon />
            Try Again
          </button>
        }
      />
    );
  }

  if (!data || !visible) {
    return <p className="grid min-h-dvh place-items-center text-sm text-slate-500">Loading…</p>;
  }

  const current = TABS.find((t) => t.id === tab)!;
  const counts: Record<Tab, number> = {
    handoffs: data.handoffs.filter((h) => !h.resolved).length,
    conversations: data.conversations.length,
    bookings: data.bookings.length,
    refunds: data.refunds.filter((r) => r.status === "awaiting_manager").length,
  };

  return (
    <div className="min-h-dvh lg:pl-64">
      {/* Sidebar on desktop, a top bar with tabs on smaller screens. */}
      <aside className="border-b border-slate-200 bg-white lg:fixed lg:inset-y-0 lg:left-0 lg:flex lg:w-64 lg:flex-col lg:border-r lg:border-b-0">
        <div className="flex items-center justify-between px-5 py-4 lg:py-6">
          <Image src="/logo-navbar.png" alt="Tidewell" width={180} height={63} className="h-11 w-auto" />
          <button type="button" onClick={logout} className="text-sm font-semibold text-brand-dark lg:hidden">
            Sign out
          </button>
        </div>
        <nav aria-label="Sections" className="flex gap-1 overflow-x-auto px-3 pb-3 lg:flex-col lg:pb-0">
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-current={tab === item.id ? "page" : undefined}
              onClick={() => setTab(item.id)}
              className={`flex shrink-0 items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold transition ${
                tab === item.id ? "bg-brand/10 text-brand-dark" : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              <Icon>{item.icon}</Icon>
              <span className="flex-1 text-left">{item.title}</span>
              {counts[item.id] > 0 && (
                <span
                  className={`rounded-full px-2 py-0.5 text-xs ${
                    item.id === "handoffs" ? "bg-red-600 text-white" : "bg-slate-200 text-slate-700"
                  }`}
                >
                  {counts[item.id]}
                </span>
              )}
            </button>
          ))}
        </nav>
        {user && (
          <div className="mt-auto hidden border-t border-slate-200 p-4 lg:block">
            <p className="text-sm font-semibold text-navy">{user.full_name}</p>
            <p className="text-xs text-slate-500 capitalize">{user.role}</p>
            <button
              type="button"
              onClick={logout}
              className="mt-3 w-full rounded-lg py-2 text-sm font-semibold text-brand-dark ring-1 ring-slate-200 hover:bg-slate-50"
            >
              Sign out
            </button>
          </div>
        )}
      </aside>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="text-2xl font-bold text-navy">{current.title}</h1>
            <p className="mt-1 text-sm text-slate-500">{current.hint}</p>
          </div>
          <p className="text-xs text-slate-500" aria-live="polite">
            {unreachable
              ? "Connection lost. Retrying…"
              : updated && `Updated ${updated.toLocaleTimeString([], { timeStyle: "short" })}`}
          </p>
        </div>

        <Stats {...data} />

        <section className={CARD} aria-label={current.title}>
          <div className="flex flex-col gap-3 border-b border-slate-200 p-4 sm:flex-row sm:items-center">
            <label className="relative flex-1">
              <span className="sr-only">Search {current.title.toLowerCase()}</span>
              <svg
                viewBox="0 0 24 24"
                aria-hidden
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 fill-none stroke-slate-400 stroke-2"
              >
                <circle cx="11" cy="11" r="7" />
                <path d="m20 20-3.5-3.5" />
              </svg>
              <input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search…"
                className="w-full rounded-lg border border-slate-200 py-2 pr-3 pl-9 text-sm outline-none focus:border-brand focus:ring-2 focus:ring-brand/20"
              />
            </label>
            {tab === "handoffs" && (
              <div className="flex rounded-lg bg-slate-100 p-1 text-sm" role="group" aria-label="Show">
                {(["open", "resolved", "all"] as const).map((value) => (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={filter === value}
                    onClick={() => setFilter(value)}
                    className={`rounded-md px-3 py-1 font-semibold capitalize ${
                      filter === value ? "bg-white text-navy shadow-sm" : "text-slate-500"
                    }`}
                  >
                    {value}
                  </button>
                ))}
              </div>
            )}
          </div>

          {error && (
            <p role="alert" className="border-b border-red-100 bg-red-50 px-5 py-2 text-sm text-red-700">
              {error}
            </p>
          )}

          {tab === "handoffs" && (
            <HandoffList handoffs={visible.handoffs} onOpen={setOpen} onResolve={resolveHandoff} />
          )}
          {tab === "conversations" && (
            <ConversationTable conversations={visible.conversations} onOpen={setOpen} />
          )}
          {tab === "bookings" && <BookingTable bookings={visible.bookings} onOpen={setOpen} />}
          {tab === "refunds" && (
            <RefundTable refunds={visible.refunds} onOpen={setOpen} onDecide={decideRefund} />
          )}
        </section>
      </main>

      {open && <ConversationDrawer id={open} onClose={() => setOpen(null)} onChanged={load} />}
    </div>
  );
}
