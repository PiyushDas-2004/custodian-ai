import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Custodian AI | Accounts Payable",
  description: "Governed invoice operations for a synthetic banking sandbox.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>{children}</body>
    </html>
  );
}
