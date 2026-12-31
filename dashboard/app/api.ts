/** Typed access to the auth and admin API. Paths start after /api. */

export type User = { username: string; full_name: string; role: string };

/** "assistant": AI handling it; "needs_staff": handed off, nobody replied; "with_staff". */
export type ConversationStatus = "assistant" | "needs_staff" | "with_staff";

export type Conversation = {
  id: string;
  created_at: string;
  first_message: string;
  messages: number;
  open_handoffs: number;
  status: ConversationStatus;
  reason: string | null;
};
export type Message = {
  id: number;
  role: "user" | "assistant" | "staff";
  content: string;
  created_at: string;
};
export type Handoff = {
  id: number;
  conversation_id: string;
  category: string;
  reason: string;
  summary: string;
  contact: string | null;
  resolved: boolean;
  created_at: string;
};
export type ConversationDetail = { messages: Message[]; handoffs: Handoff[]; with_staff: boolean };
export type Booking = {
  id: number;
  conversation_id: string;
  customer_name: string;
  phone: string;
  address: string;
  neighbourhood: string;
  appliance: string;
  brand: string;
  fault: string;
  visit_date: string;
  window: string;
  technician: string;
  warranty: boolean;
};
export type Refund = {
  id: number;
  conversation_id: string;
  order_id: string;
  amount: string;
  reason: string;
  status: "approved" | "awaiting_manager" | "declined";
  created_at: string;
};

export class Unauthorized extends Error {}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
  });
  if (response.status === 401) throw new Unauthorized("Please sign in.");
  if (response.status === 403) throw new Unauthorized("This account has no admin access.");
  if (response.status === 409) throw new Error("This was already decided. The list is refreshed.");
  if (!response.ok) throw new Error("The request failed. Please try again.");
  return (response.status === 204 ? undefined : await response.json()) as T;
}

/** The API stores UTC without a zone suffix; show it in the viewer's local time. */
export function when(value: string, options?: Intl.DateTimeFormatOptions): string {
  return new Date(`${value.replace(/Z$/, "")}Z`).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
    ...options,
  });
}

/** "not_in_documents" → "Not in documents". */
export function label(value: string): string {
  const text = value.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}
