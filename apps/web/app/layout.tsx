import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });

export const metadata: Metadata = {
  title: "TaxHub — Anfrage-Assistent für Steuerkanzleien",
  description:
    "KI-gestützte Mandantenanfrage mit belegten Antworten aus Gesetz und Kanzleiwissen. Quellenbasiert, mit Eskalation an den Berufsträger.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="de" className={inter.variable}>
      <body className="min-h-screen bg-paper text-ink antialiased">{children}</body>
    </html>
  );
}
