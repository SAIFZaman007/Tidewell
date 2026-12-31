import { Fragment, type ReactNode } from "react";

/**
 * Shows a chat message with the small amount of formatting the assistant is told to use
 * (see RULES in backend/app/services/agent/prompt.py):
 *   - paragraphs (blank line between them)
 *   - bullet lines ("- ", "* " or "• ") and numbered lines ("1. " or "1) ")
 *   - **bold**
 *   - phone numbers like (555) 010-0100 and email addresses become tap-to-call and
 *     tap-to-email links
 * It builds React elements and never inserts HTML, so message text cannot inject markup.
 */

type Block =
  | { kind: "paragraph"; lines: string[] }
  | { kind: "bullets" | "numbers"; items: string[] };

const BULLET = /^\s*[-*•]\s+(.*)$/;
const NUMBER = /^\s*\d+[.)]\s+(.*)$/;

function parse(text: string): Block[] {
  const blocks: Block[] = [];
  for (const line of text.replace(/\r\n/g, "\n").split("\n")) {
    const last = blocks.at(-1);
    const bullet = BULLET.exec(line);
    const number = bullet ? null : NUMBER.exec(line);
    if (!line.trim()) {
      blocks.push({ kind: "paragraph", lines: [] }); // a blank line ends the block
    } else if (bullet || number) {
      const kind = bullet ? "bullets" : "numbers";
      const item = (bullet ?? number)![1];
      if (last?.kind === kind) last.items.push(item);
      else blocks.push({ kind, items: [item] });
    } else if (last?.kind === "paragraph") {
      last.lines.push(line.trim());
    } else {
      blocks.push({ kind: "paragraph", lines: [line.trim()] });
    }
  }
  return blocks.filter((block) => (block.kind === "paragraph" ? block.lines.length : true));
}

// Phone numbers in the company's format, and email addresses.
const CONTACT = /(\(\d{3}\) \d{3}-\d{4}|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)/g;

/** Phone numbers and email addresses inside text, as links. */
function linkify(text: string): ReactNode {
  return text.split(CONTACT).map((part, index) => {
    if (index % 2 === 0) return <Fragment key={index}>{part}</Fragment>; // plain text
    const href = part.includes("@") ? `mailto:${part}` : `tel:${part.replace(/\D/g, "")}`;
    return (
      <a key={index} href={href} className="font-semibold underline underline-offset-2">
        {part}
      </a>
    );
  });
}

/** **bold** inside a line, with contacts linked. */
function inline(text: string): ReactNode {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, index) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
      <strong key={index} className="font-semibold">
        {linkify(part.slice(2, -2))}
      </strong>
    ) : (
      <Fragment key={index}>{linkify(part)}</Fragment>
    ),
  );
}

export function RichText({ text }: { text: string }) {
  return (
    <div className="space-y-2 break-words">
      {parse(text).map((block, index) => {
        if (block.kind === "paragraph") {
          return (
            <p key={index}>
              {block.lines.map((line, lineIndex) => (
                <Fragment key={lineIndex}>
                  {lineIndex > 0 && <br />}
                  {inline(line)}
                </Fragment>
              ))}
            </p>
          );
        }
        const List = block.kind === "bullets" ? "ul" : "ol";
        return (
          <List
            key={index}
            className={`space-y-1 pl-5 ${block.kind === "bullets" ? "list-disc" : "list-decimal"} marker:text-brand`}
          >
            {block.items.map((item, itemIndex) => (
              <li key={itemIndex}>{inline(item)}</li>
            ))}
          </List>
        );
      })}
    </div>
  );
}
