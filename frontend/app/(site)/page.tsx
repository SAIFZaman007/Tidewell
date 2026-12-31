import Image from "next/image";
import type { ReactNode } from "react";
import { OpenChatButton } from "../chat-widget";

/*
 * Landing page. Every fact here comes from the client's knowledge documents in
 * backend/data/knowledge (price list from 1 March 2026, service areas, warranty, booking guide).
 * Update both together.
 */

const PHONE = "(555) 010-0100";

const SERVICES = [
  { name: "Washing machines", detail: "Not draining, drum bearings" },
  { name: "Electric dryers", detail: "Not heating" },
  { name: "Dishwashers", detail: "Not draining" },
  { name: "Fridges and freezers", detail: "Not cooling" },
  { name: "Electric ovens and cooktops", detail: "Heating elements" },
  { name: "Built-in microwaves", detail: "Built-in only, not countertop" },
];

const STEPS = [
  { title: "Tell us the fault", text: "Use the chat or call the office." },
  { title: "Pick a visit window", text: "Morning, afternoon or evening, Monday to Saturday." },
  { title: "Price before work", text: "The technician diagnoses and confirms the price first." },
  { title: "Pay after the job", text: "Card, cash or bank transfer. Invoice by email." },
];

const FEES = [
  { item: "Diagnostic visit", price: "$79", note: "Waived if you approve the repair on the same visit" },
  { item: "Labour", price: "$95 / hour", note: "Billed in 30-minute steps, one hour minimum" },
  { item: "Travel fee", price: "$0 or $25", note: "Zone A free, Zone B $25" },
  { item: "Same-day visit", price: "+ $40", note: "Ask before 10:00, if a technician is free" },
];

const TYPICAL = [
  ["Washing machine not draining", "$140 to $240"],
  ["Washing machine drum bearing", "$280 to $420"],
  ["Dryer not heating", "$150 to $260"],
  ["Dishwasher not draining", "$120 to $220"],
  ["Refrigerator not cooling", "$180 to $450"],
  ["Electric oven heating element", "$160 to $280"],
  ["Built-in microwave repair", "$150 to $300"],
];

const ZONES = [
  { name: "Zone A", fee: "No travel fee", areas: ["Harlow Bay Central", "Eastgate", "Marlow Heights"] },
  { name: "Zone B", fee: "$25 travel fee", areas: ["Pinecrest", "Old Harbor", "Fenwick"] },
];

const WINDOWS = [
  ["Morning", "8:00 to 12:00"],
  ["Afternoon", "12:00 to 16:00"],
  ["Evening", "16:00 to 19:00"],
];

const ASSISTANT_CAN = [
  "Answer questions about prices, areas and warranty",
  "Check where your order is",
  "Book a visit",
];

/* Simple line icons drawn for this page (24px grid, currentColor). */
const ICON = "h-6 w-6 shrink-0 fill-none stroke-current stroke-2 [stroke-linecap:round] [stroke-linejoin:round]";

function ChatIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className={ICON}>
      <path d="M4 5h16v11H9l-5 4z" />
      <path d="M8 10.5h.01M12 10.5h.01M16 10.5h.01" strokeWidth="3" />
    </svg>
  );
}

function PhoneIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className={ICON}>
      <path d="M5 3h4l2 5-2.5 1.5a11 11 0 0 0 6 6L16 13l5 2v4a2 2 0 0 1-2 2A17 17 0 0 1 3 5a2 2 0 0 1 2-2z" />
    </svg>
  );
}

const TRUST = [
  {
    lines: ["90-day", "labour warranty"],
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden className={`${ICON} h-9 w-9`}>
        <path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z" />
        <path d="M8.5 12l2.5 2.5 4.5-5" />
      </svg>
    ),
  },
  {
    lines: ["12-month", "parts warranty"],
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden className={`${ICON} h-9 w-9`}>
        <rect x="3.5" y="5" width="17" height="15" rx="2" />
        <path d="M3.5 10h17M8 3v4M16 3v4M8 14h2M14 14h2M8 17h2" />
      </svg>
    ),
  },
  {
    lines: ["Pay after", "the job"],
    icon: (
      <svg viewBox="0 0 24 24" aria-hidden className={`${ICON} h-9 w-9`}>
        <rect x="2.5" y="5" width="19" height="14" rx="2" />
        <path d="M2.5 10h19M6.5 15h4" />
      </svg>
    ),
  },
];

function Section({ id, title, intro, children, tint = false }: {
  id: string;
  title: string;
  intro?: string;
  children: ReactNode;
  tint?: boolean;
}) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className={`scroll-mt-20 ${tint ? "bg-white" : ""}`}>
      <div className="mx-auto max-w-6xl px-4 py-14 sm:py-20">
        <h2 id={`${id}-title`} className="text-2xl font-bold tracking-tight sm:text-3xl">
          {title}
        </h2>
        {intro && <p className="mt-2 max-w-prose text-slate-600">{intro}</p>}
        <div className="mt-8">{children}</div>
      </div>
    </section>
  );
}

function Check() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden className="mt-0.5 h-5 w-5 shrink-0 fill-aqua">
      <path d="M8.1 13.6 4.5 10l-1.4 1.4 5 5 9-9-1.4-1.4z" />
    </svg>
  );
}

export default function Home() {
  return (
    <>
      {/*
        Hero: fills the screen below the 4.5rem header, with the photo as its background
        on every screen size.
        Desktop: the text sits on the photo's light left side.
        Phones and tablets: the photo is cropped to the technician, and a light veil keeps
        the text readable over it.
      */}
      <section className="relative isolate flex min-h-[calc(100svh-4.5rem)] flex-col justify-center overflow-hidden">
        <div className="absolute inset-0 -z-10">
          <Image
            src="/hero.webp"
            alt="A Tidewell technician repairing a washing machine in a customer's home"
            fill
            priority
            quality={90}
            sizes="100vw"
            className="object-cover object-[72%_center] lg:object-left"
          />
          {/* Phones and tablets: a veil, lightest at the bottom where the photo shows most. */}
          <div
            aria-hidden
            className="absolute inset-0 bg-gradient-to-b from-white/90 via-white/75 to-white/45 lg:hidden"
          />
          {/* Desktop: a soft light fade keeps the text readable over the photo. */}
          <div
            aria-hidden
            className="absolute inset-0 hidden bg-gradient-to-r from-white/85 via-white/50 via-40% to-transparent to-60% lg:block"
          />
        </div>

        <div className="mx-auto w-full max-w-6xl px-4 py-12 sm:py-16 lg:py-20">
          {/* Column width keeps the text left of the technician at every desktop size. */}
          <div className="max-w-xl lg:max-w-[34rem] 2xl:max-w-[40rem]">
            {/* One line on every phone: the size follows the screen width up to 0.875rem. */}
            <p className="flex items-center gap-2 text-[clamp(0.55rem,2.75vw,0.875rem)] font-semibold whitespace-nowrap text-brand-dark uppercase sm:gap-3 sm:tracking-wider">
              <span aria-hidden className="h-0.5 w-6 shrink-0 rounded-full bg-aqua sm:w-10" />
              Home appliance repair in Harlow Bay since 2014
            </p>
            <h1 className="mt-5 text-4xl leading-[1.05] font-extrabold tracking-tight text-navy sm:text-6xl 2xl:text-7xl">
              Broken appliance?
              <br />
              We fix it <span className="text-brand">at your home.</span>
            </h1>
            <p className="mt-6 text-lg text-slate-700 sm:text-xl">
              Washing machines, dryers, dishwashers, fridges, electric ovens and built-in
              microwaves. You get the price before any work starts, and pay when the job is done.
            </p>

            <div className="mt-9 flex flex-wrap gap-4">
              <OpenChatButton className="inline-flex items-center gap-3 rounded-full bg-aqua px-7 py-4 text-lg font-semibold text-navy shadow-lg shadow-aqua/30 transition hover:bg-brand hover:text-white">
                <ChatIcon />
                Chat with us
              </OpenChatButton>
              <a
                href={`tel:${PHONE.replace(/\D/g, "")}`}
                className="inline-flex items-center gap-3 rounded-full border-2 border-navy bg-white/70 px-7 py-4 text-lg font-semibold text-navy transition hover:bg-navy hover:text-white"
              >
                <PhoneIcon />
                Call {PHONE}
              </a>
            </div>

            <ul className="mt-12 grid gap-5 sm:flex sm:gap-0 sm:divide-x sm:divide-mist">
              {TRUST.map(({ icon, lines }) => (
                <li key={lines.join(" ")} className="flex items-center gap-3 sm:px-6 sm:first:pl-0">
                  <span className="text-brand">{icon}</span>
                  <span className="text-sm leading-snug font-medium text-navy">
                    {lines.map((line) => (
                      <span key={line} className="block">
                        {line}
                      </span>
                    ))}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      <Section
        id="services"
        title="What we repair"
        intro="All mainstream brands, except Vellmar and Osterby."
      >
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {SERVICES.map((service) => (
            <li key={service.name} className="rounded-2xl border border-mist bg-white p-5">
              <p className="font-semibold">{service.name}</p>
              <p className="mt-1 text-sm text-slate-600">{service.detail}</p>
            </li>
          ))}
        </ul>
        <p className="mt-6 rounded-xl border-l-4 border-aqua bg-white p-4 text-sm">
          We do not repair gas appliances, commercial equipment, small appliances, air
          conditioning or electronics.
        </p>
      </Section>

      <Section id="how" title="How it works" tint>
        <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((step, index) => (
            <li key={step.title} className="rounded-2xl bg-slate-50 p-5">
              <span className="grid h-9 w-9 place-items-center rounded-full bg-brand-dark font-bold text-white">
                {index + 1}
              </span>
              <p className="mt-4 font-semibold">{step.title}</p>
              <p className="mt-1 text-sm text-slate-600">{step.text}</p>
            </li>
          ))}
        </ol>
        <div className="mt-6 grid gap-4 rounded-2xl border border-mist p-5 md:grid-cols-[auto_1fr] md:items-center md:gap-8">
          <div>
            <p className="font-semibold">Visit windows</p>
            <p className="mt-1 text-sm text-slate-600">
              Monday to Saturday. No evening visits on Saturday.
            </p>
          </div>
          <ul className="grid gap-3 sm:grid-cols-3">
            {WINDOWS.map(([name, time]) => (
              <li key={name} className="flex justify-between rounded-xl bg-slate-50 px-4 py-3 text-sm">
                <span className="font-medium">{name}</span>
                <span className="text-slate-600">{time}</span>
              </li>
            ))}
          </ul>
          <p className="text-sm text-slate-600 md:col-span-2">
            You get a window, not an exact time. The technician calls about 30 minutes before
            arriving.
          </p>
        </div>
      </Section>

      <Section
        id="prices"
        title="Prices"
        intro="From our price list effective 1 March 2026. The technician confirms the final price on site before any work starts."
      >
        <div className="grid gap-6 lg:grid-cols-2">
          <ul className="grid gap-3">
            {FEES.map((fee) => (
              <li key={fee.item} className="rounded-2xl border border-mist bg-white p-5">
                <div className="flex items-baseline justify-between gap-4">
                  <p className="font-semibold">{fee.item}</p>
                  <p className="text-lg font-bold text-brand-dark">{fee.price}</p>
                </div>
                <p className="mt-1 text-sm text-slate-600">{fee.note}</p>
              </li>
            ))}
          </ul>
          <div className="overflow-hidden rounded-2xl border border-mist bg-white">
            <table className="w-full text-left text-sm">
              <caption className="bg-navy px-5 py-3 text-left font-semibold text-white">
                Typical repair costs (parts and labour)
              </caption>
              <tbody>
                {TYPICAL.map(([repair, range]) => (
                  <tr key={repair} className="border-t border-mist first:border-0">
                    <th scope="row" className="px-5 py-3 font-normal">
                      {repair}
                    </th>
                    <td className="px-5 py-3 text-right font-semibold whitespace-nowrap">{range}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </Section>

      <Section id="warranty" title="Warranty and Tidewell Care" tint>
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl bg-slate-50 p-6">
            <p className="font-semibold">Every completed repair has a warranty</p>
            <ul className="mt-4 space-y-2 text-sm">
              <li className="flex gap-2"><Check />Labour: 90 days from the repair</li>
              <li className="flex gap-2"><Check />Parts we install: 12 months</li>
              <li className="flex gap-2"><Check />Same fault returns: we come back at no cost</li>
            </ul>
          </div>
          <div className="rounded-2xl bg-slate-50 p-6">
            <p className="font-semibold">
              Tidewell Care <span className="text-brand-dark">$149 per year</span>
            </p>
            <ul className="mt-4 space-y-2 text-sm">
              <li className="flex gap-2"><Check />One yearly check-up for up to three appliances</li>
              <li className="flex gap-2"><Check />15% off labour on repairs during the plan year</li>
              <li className="flex gap-2"><Check />Priority booking</li>
            </ul>
            <p className="mt-4 text-xs text-slate-600">Parts not covered. Call the office to join.</p>
          </div>
        </div>
      </Section>

      <Section id="areas" title="Where we work" intro="We do not serve any area outside these two zones.">
        <div className="grid gap-4 md:grid-cols-2">
          {ZONES.map((zone) => (
            <div key={zone.name} className="rounded-2xl border border-mist bg-white p-6">
              <div className="flex items-baseline justify-between">
                <p className="text-lg font-semibold">{zone.name}</p>
                <p className="text-sm font-semibold text-brand-dark">{zone.fee}</p>
              </div>
              <ul className="mt-4 flex flex-wrap gap-2">
                {zone.areas.map((area) => (
                  <li key={area} className="rounded-full bg-mist/40 px-3 py-1 text-sm">
                    {area}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </Section>

      <Section id="help" title="Need help?" tint>
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="flex flex-col justify-between gap-8 rounded-3xl bg-navy p-8 text-white sm:p-10">
            <div>
              <div className="flex items-center gap-4">
                <Image src="/chatbot-icon.png" alt="" width={56} height={56} className="h-14 w-14" />
                <h3 className="text-2xl font-bold">Ask Tidewell</h3>
              </div>
              <p className="mt-4 text-mist">
                Our chat assistant passes you to the office when a person is needed.
              </p>
              <ul className="mt-6 space-y-3">
                {ASSISTANT_CAN.map((item) => (
                  <li key={item} className="flex gap-2">
                    <Check />
                    {item}
                  </li>
                ))}
              </ul>
            </div>
            <div className="flex flex-wrap items-center gap-4">
              <OpenChatButton className="inline-flex items-center gap-3 rounded-full bg-aqua px-6 py-3 font-semibold text-navy transition hover:bg-white">
                <ChatIcon />
                Open chat
              </OpenChatButton>
              <a href={`tel:${PHONE.replace(/\D/g, "")}`} className="font-semibold underline">
                or call {PHONE}
              </a>
            </div>
          </div>

          <div className="grid gap-6">
            <div className="rounded-3xl border border-mist bg-slate-50 p-8">
              <p className="text-lg font-semibold">Checking an order?</p>
              <p className="mt-2 text-slate-600">
                Have your order number ready, and the last 4 digits of the phone number on the
                order.
              </p>
            </div>
            <div role="note" className="rounded-3xl border border-red-200 bg-red-50 p-8">
              <p className="text-lg font-semibold text-red-900">Smell gas?</p>
              <p className="mt-2 text-red-900">
                Leave the building, avoid switches and flames, and call the gas emergency line or
                911 from outside. If there is fire, call 911.
              </p>
            </div>
          </div>
        </div>
      </Section>
    </>
  );
}
