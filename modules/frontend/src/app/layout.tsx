import type { Metadata } from "next";
import { Atkinson_Hyperlegible, IBM_Plex_Mono } from "next/font/google";

import { LocaleProvider } from "@/i18n/LocaleProvider";

import "./globals.css";

const ui = Atkinson_Hyperlegible({
  weight: ["400", "700"],
  subsets: ["latin"],
  variable: "--font-ui",
  display: "swap",
});

const code = IBM_Plex_Mono({
  weight: ["400", "500"],
  subsets: ["latin"],
  variable: "--font-code",
  display: "swap",
});

// proxy.ts emits a per-request strict-dynamic CSP nonce; static prerendered HTML
// cannot carry per-request nonces and would block Next.js script hydration.
export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "VetPharma Track",
  description: "Multi-tenant veterinary and farm-supply inventory workbench",
  applicationName: "VetPharma Track",
  icons: {
    icon: [
      { url: "/favicon.ico", sizes: "any" },
      { url: "/icons/icon-32.png", sizes: "32x32", type: "image/png" },
      { url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
    ],
    apple: [{ url: "/apple-touch-icon.png", sizes: "180x180", type: "image/png" }],
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    // lang + body attrs can differ after paint (locale effect, browser tooling).
    <html lang="en" suppressHydrationWarning>
      <body className={`${ui.variable} ${code.variable} antialiased`} suppressHydrationWarning>
        <LocaleProvider>{children}</LocaleProvider>
      </body>
    </html>
  );
}
