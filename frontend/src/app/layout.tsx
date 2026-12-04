import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "FollowUpFinder — AI Business Note & Follow-Up Manager",
  description:
    "Convert natural-language business notes into structured follow-up actions with AI extraction and human review.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
