"use client";

import Image from "next/image";
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import { Chat } from "./chat";

/**
 * One chat for the whole site: a floating chatbot button (bottom-right) opens a panel.
 * Any "Chat with us" button opens the same panel through useChatWidget(), so there is
 * only ever one conversation. The panel stays mounted while closed, so the conversation
 * survives closing and reopening it.
 */

const ChatWidgetContext = createContext<{ open: () => void }>({ open: () => {} });

export function useChatWidget() {
  return useContext(ChatWidgetContext);
}

/** Wrap the page in this; it renders the floating button and the chat panel. */
export function ChatWidgetProvider({ children }: { children: ReactNode }) {
  const [isOpen, setIsOpen] = useState(false);
  // Office replies that arrived while the panel was closed (shown as a badge).
  const [unread, setUnread] = useState(0);
  const addUnread = useCallback((count: number) => setUnread((n) => n + count), []);

  // Opening the panel shows the replies, so the badge clears.
  useEffect(() => {
    if (isOpen) setUnread(0);
  }, [isOpen]);

  // Escape closes the panel.
  useEffect(() => {
    if (!isOpen) return;
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && setIsOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen]);

  return (
    <ChatWidgetContext.Provider value={{ open: () => setIsOpen(true) }}>
      {children}

      <div
        id="chat-panel"
        hidden={!isOpen}
        className="fixed inset-0 z-50 sm:inset-auto sm:right-6 sm:bottom-28 sm:h-[min(40rem,calc(100dvh-9rem))] sm:w-[26rem] sm:overflow-hidden sm:rounded-2xl sm:border sm:border-mist sm:shadow-2xl"
      >
        <Chat active={isOpen} onClose={() => setIsOpen(false)} onUnread={addUnread} />
      </div>

      <button
        type="button"
        onClick={() => setIsOpen((open) => !open)}
        aria-expanded={isOpen}
        aria-controls="chat-panel"
        aria-label={isOpen ? "Close chat" : "Open chat with Tidewell"}
        className={`fixed right-5 bottom-5 z-50 grid h-18 w-18 place-items-center rounded-full bg-white shadow-xl ring-1 ring-mist transition hover:scale-105 sm:right-6 sm:bottom-6 ${
          isOpen ? "max-sm:hidden" : ""
        }`}
      >
        <Image src="/chatbot-icon.png" alt="" width={56} height={56} className="h-14 w-14" />
        {unread > 0 && (
          <span className="absolute -top-1 -right-1 grid h-6 min-w-6 place-items-center rounded-full bg-red-600 px-1.5 text-xs font-bold text-white ring-2 ring-white">
            {unread}
            <span className="sr-only"> new messages from our office</span>
          </span>
        )}
      </button>
    </ChatWidgetContext.Provider>
  );
}

/** A button anywhere on the page that opens the chat panel. */
export function OpenChatButton({ className, children }: { className?: string; children: ReactNode }) {
  const { open } = useChatWidget();
  return (
    <button type="button" onClick={open} className={className}>
      {children}
    </button>
  );
}
