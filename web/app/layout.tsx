import type { Metadata } from "next";
import { BackendProvider } from "@/components/backend-context";
import { NotificationProvider } from "@/components/ui/notification";
import "./globals.css";

export const metadata: Metadata = {
  title: "Legal Pattern System",
  description:
    "Learn a firm's own filing patterns from its past documents, draft new filings from them, and learn from what the lawyer changes.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>
        <BackendProvider>{children}</BackendProvider>
        <NotificationProvider />
      </body>
    </html>
  );
}
