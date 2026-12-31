"use client";

import type { ReactNode } from "react";
import {
  type Booking,
  type Conversation,
  type ConversationStatus,
  type Handoff,
  label,
  type Refund,
  when,
} from "./api";

/* Building blocks of the admin dashboard: badges, summary cards and the four lists. */

const TONES = {
  red: "bg-red-50 text-red-700 ring-red-200",
  amber: "bg-amber-50 text-amber-800 ring-amber-200",
  green: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  blue: "bg-sky-50 text-sky-800 ring-sky-200",
  grey: "bg-slate-100 text-slate-600 ring-slate-200",
};

export function Badge({ tone, children }: { tone: keyof typeof TONES; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap ring-1 ring-inset ${TONES[tone]}`}
    >
      {children}
    </span>
  );
}

const STATUS: Record<ConversationStatus, [keyof typeof TONES, string]> = {
  needs_staff: ["red", "Needs staff"],
  with_staff: ["amber", "With staff"],
  assistant: ["green", "Assistant"],
};

export function StatusBadge({ status }: { status: ConversationStatus }) {
  const [tone, text] = STATUS[status];
  return <Badge tone={tone}>{text}</Badge>;
}

const REFUND: Record<Refund["status"], [keyof typeof TONES, string]> = {
  awaiting_manager: ["amber", "Awaiting decision"],
  approved: ["green", "Approved"],
  declined: ["grey", "Declined"],
};

export const CARD = "rounded-2xl border border-slate-200 bg-white shadow-sm";
export const LINK_BUTTON =
  "rounded-lg px-3 py-1.5 text-sm font-semibold text-brand-dark ring-1 ring-slate-200 transition hover:bg-slate-50 hover:ring-brand";
export const PRIMARY_BUTTON =
  "rounded-lg bg-brand-dark px-3 py-1.5 text-sm font-semibold text-white transition hover:bg-navy disabled:opacity-50";

/** Four numbers the office checks first. */
export function Stats({
  handoffs,
  conversations,
  bookings,
  refunds,
}: {
  handoffs: Handoff[];
  conversations: Conversation[];
  bookings: Booking[];
  refunds: Refund[];
}) {
  const items = [
    {
      title: "Open handoffs",
      value: handoffs.filter((h) => !h.resolved).length,
      hint: "Waiting for the office",
      accent: "bg-red-500",
    },
    {
      title: "Conversations",
      value: conversations.length,
      hint: `${conversations.filter((c) => c.status !== "assistant").length} need a person`,
      accent: "bg-brand",
    },
    {
      title: "Bookings",
      value: bookings.length,
      hint: "Created by the assistant",
      accent: "bg-aqua",
    },
    {
      title: "Refunds to decide",
      value: refunds.filter((r) => r.status === "awaiting_manager").length,
      hint: "Above the $150 limit",
      accent: "bg-amber-400",
    },
  ];
  return (
    <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
      {items.map((item) => (
        <div key={item.title} className={`${CARD} relative overflow-hidden p-4 sm:p-5`}>
          <span aria-hidden className={`absolute inset-y-0 left-0 w-1 ${item.accent}`} />
          <p className="text-sm font-medium text-slate-500">{item.title}</p>
          <p className="mt-1 text-2xl font-bold text-navy sm:text-3xl">{item.value}</p>
          <p className="mt-1 text-xs text-slate-500">{item.hint}</p>
        </div>
      ))}
    </div>
  );
}

/** Empty state shown inside a list. */
function Empty({ children }: { children: ReactNode }) {
  return <p className="px-6 py-12 text-center text-sm text-slate-500">{children}</p>;
}

/** Everything the assistant handed to a person, newest open first, with its reason. */
export function HandoffList({
  handoffs,
  onOpen,
  onResolve,
}: {
  handoffs: Handoff[];
  onOpen: (conversationId: string) => void;
  onResolve: (handoff: Handoff) => void;
}) {
  if (!handoffs.length) return <Empty>Nothing matches. Handoffs appear here.</Empty>;
  return (
    <ul className="divide-y divide-slate-100">
      {handoffs.map((item) => (
        <li key={item.id} className="flex flex-col gap-3 px-5 py-4 md:flex-row md:items-start">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={item.resolved ? "grey" : "red"}>{item.resolved ? "Resolved" : "Open"}</Badge>
              <Badge tone="blue">{label(item.category)}</Badge>
              <span className="text-xs text-slate-500">{when(item.created_at)}</span>
            </div>
            <p className="mt-2 font-semibold text-navy">
              <span className="sr-only">Reason: </span>
              {item.reason}
            </p>
            <p className="mt-1 line-clamp-2 text-sm text-slate-600">{item.summary}</p>
            {item.contact && <p className="mt-1 text-sm text-slate-600">Contact: {item.contact}</p>}
          </div>
          <div className="flex shrink-0 gap-2">
            <button type="button" className={LINK_BUTTON} onClick={() => onOpen(item.conversation_id)}>
              Open chat
            </button>
            {!item.resolved && (
              <button type="button" className={PRIMARY_BUTTON} onClick={() => onResolve(item)}>
                Resolve
              </button>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}

const TH = "px-5 py-3 text-left text-xs font-semibold tracking-wide text-slate-500 uppercase";
const TD = "px-5 py-3 align-top text-sm";

/** A table that scrolls sideways on small screens. */
function Table({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[44rem]">
        <thead className="border-b border-slate-200 bg-slate-50/70">
          <tr>
            {head.map((title, index) => (
              <th key={index} scope="col" className={TH}>
                {title}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">{children}</tbody>
      </table>
    </div>
  );
}

export function ConversationTable({
  conversations,
  onOpen,
}: {
  conversations: Conversation[];
  onOpen: (conversationId: string) => void;
}) {
  if (!conversations.length) return <Empty>Nothing matches. Chats appear here.</Empty>;
  return (
    <Table head={["Started", "First message", "Status", "Reason", "Messages", ""]}>
      {conversations.map((item) => (
        <tr key={item.id} className="hover:bg-slate-50/60">
          <td className={`${TD} whitespace-nowrap text-slate-500`}>{when(item.created_at)}</td>
          <td className={`${TD} max-w-xs`}>
            <p className="line-clamp-2 font-medium text-navy">{item.first_message || "(empty)"}</p>
          </td>
          <td className={TD}>
            <StatusBadge status={item.status} />
          </td>
          <td className={`${TD} max-w-56 text-slate-600`}>{item.reason ?? "—"}</td>
          <td className={`${TD} text-slate-600`}>{item.messages}</td>
          <td className={`${TD} text-right`}>
            <button type="button" className={LINK_BUTTON} onClick={() => onOpen(item.id)}>
              Open
            </button>
          </td>
        </tr>
      ))}
    </Table>
  );
}

export function BookingTable({
  bookings,
  onOpen,
}: {
  bookings: Booking[];
  onOpen: (conversationId: string) => void;
}) {
  if (!bookings.length) return <Empty>Nothing matches. Bookings appear here.</Empty>;
  return (
    <Table head={["Ref", "Visit", "Customer", "Appliance and fault", "Technician", ""]}>
      {bookings.map((item) => (
        <tr key={item.id} className="hover:bg-slate-50/60">
          <td className={`${TD} font-semibold whitespace-nowrap text-navy`}>BK-{item.id}</td>
          <td className={`${TD} whitespace-nowrap`}>
            <p className="font-medium text-navy">
              {when(`${item.visit_date}T12:00:00`, { dateStyle: "medium", timeStyle: undefined })}
            </p>
            <p className="text-slate-500">{label(item.window)}</p>
          </td>
          <td className={TD}>
            <p className="font-medium text-navy">{item.customer_name}</p>
            <p className="text-slate-500">{item.phone}</p>
            <p className="text-slate-500">
              {item.address}, {item.neighbourhood}
            </p>
          </td>
          <td className={`${TD} max-w-xs`}>
            <p className="font-medium text-navy">
              {item.brand} {item.appliance.replaceAll("_", " ")}
              {item.warranty && (
                <span className="ml-2">
                  <Badge tone="blue">Warranty</Badge>
                </span>
              )}
            </p>
            <p className="text-slate-500">{item.fault}</p>
          </td>
          <td className={TD}>{item.technician}</td>
          <td className={`${TD} text-right`}>
            <button type="button" className={LINK_BUTTON} onClick={() => onOpen(item.conversation_id)}>
              Chat
            </button>
          </td>
        </tr>
      ))}
    </Table>
  );
}

export function RefundTable({
  refunds,
  onOpen,
  onDecide,
}: {
  refunds: Refund[];
  onOpen: (conversationId: string) => void;
  onDecide: (refund: Refund, approve: boolean) => void;
}) {
  if (!refunds.length) return <Empty>Nothing matches. Refund requests appear here.</Empty>;
  return (
    <Table head={["Order", "Amount", "Reason", "Status", "Requested", ""]}>
      {refunds.map((item) => {
        const [tone, text] = REFUND[item.status] ?? ["grey", label(item.status)];
        return (
          <tr key={item.id} className="hover:bg-slate-50/60">
            <td className={`${TD} font-semibold whitespace-nowrap text-navy`}>{item.order_id}</td>
            <td className={`${TD} font-semibold whitespace-nowrap`}>${item.amount}</td>
            <td className={`${TD} max-w-xs text-slate-600`}>{item.reason}</td>
            <td className={TD}>
              <Badge tone={tone}>{text}</Badge>
            </td>
            <td className={`${TD} whitespace-nowrap text-slate-500`}>{when(item.created_at)}</td>
            <td className={`${TD} text-right whitespace-nowrap`}>
              <div className="flex justify-end gap-2">
                {item.status === "awaiting_manager" && (
                  <>
                    <button type="button" className={PRIMARY_BUTTON} onClick={() => onDecide(item, true)}>
                      Approve
                    </button>
                    <button type="button" className={LINK_BUTTON} onClick={() => onDecide(item, false)}>
                      Decline
                    </button>
                  </>
                )}
                <button type="button" className={LINK_BUTTON} onClick={() => onOpen(item.conversation_id)}>
                  Chat
                </button>
              </div>
            </td>
          </tr>
        );
      })}
    </Table>
  );
}
