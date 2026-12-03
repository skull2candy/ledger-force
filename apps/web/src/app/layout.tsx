import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import { ThemeProvider } from "@/components/providers/theme-provider";
import { NotificationProvider } from "@/components/providers/notification-provider";
import { ShortcutsProvider } from "@/components/providers/shortcuts-provider";
import { SessionProvider } from "@/components/providers/session-provider";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "LedgerForge ERP — Enterprise Accounting & Financial Intelligence",
  description:
    "Multi-tenant double-entry cloud accounting, GST/statutory compliance, and executive financial intelligence.",
  icons: {
    icon: "/favicon.svg",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${inter.variable} ${jetbrainsMono.variable}`}
      suppressHydrationWarning
    >
      <body className="min-h-screen antialiased">
        <ThemeProvider>
          <NotificationProvider>
            <ShortcutsProvider>
              <SessionProvider>{children}</SessionProvider>
            </ShortcutsProvider>
          </NotificationProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
