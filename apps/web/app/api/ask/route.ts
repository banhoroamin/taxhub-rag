import { NextResponse } from "next/server";
import { beantworten } from "@/lib/antworten";

export const runtime = "nodejs";
export const maxDuration = 60;

/** The service refuses longer ones (LONGEST_QUESTION in services/rag/rag/api/app.py). */
const LAENGSTE_FRAGE = 4000;

export async function POST(req: Request) {
  const { frage } = ((await req.json().catch(() => null)) ?? {}) as { frage?: unknown };
  if (typeof frage !== "string" || frage.trim().length < 5) {
    return NextResponse.json({ fehler: "Bitte beschreiben Sie Ihr Anliegen." }, { status: 400 });
  }
  if (frage.trim().length > LAENGSTE_FRAGE) {
    return NextResponse.json(
      { fehler: `Die Anfrage ist zu lang (höchstens ${LAENGSTE_FRAGE} Zeichen).` },
      { status: 400 }
    );
  }
  return NextResponse.json(await beantworten(frage.trim(), process.env));
}
