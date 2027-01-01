import { NextResponse } from "next/server";
import { dokument } from "@/lib/antworten";

export const runtime = "nodejs";

/** A whole document, so that the page can show a cited section where it stands. */
export async function GET(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const gefunden = await dokument((await params).id, process.env);
  return gefunden
    ? NextResponse.json(gefunden)
    : NextResponse.json({ fehler: "Diese Quelle ist nicht verfügbar." }, { status: 404 });
}
