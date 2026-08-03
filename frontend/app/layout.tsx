import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Global Macro Research Assistant",
  description: "基于公开、可追溯宏观报告的研究助手。",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
