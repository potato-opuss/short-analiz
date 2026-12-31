import type { Metadata, Viewport } from "next";
import "@fontsource-variable/manrope";
import "@fontsource/instrument-serif/latin-ext-400.css";
import "@fontsource/instrument-serif/latin-ext-400-italic.css";
import "@fontsource/instrument-serif/latin-400.css";
import "@fontsource/instrument-serif/latin-400-italic.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "short analiz — dikey videonu izleyici gözüyle gör",
  description:
    "Dikey kısa videonu yükle; sanal izleyici izlesin, sıkılınca kaydırsın. Ses, altyazı, görüntü ve tempo ölçümleriyle nerede, neden koptuğunu saniye saniye gör.",
  applicationName: "short analiz",
  authors: [{ name: "short analiz" }],
  robots: { index: true, follow: true },
};

export const viewport: Viewport = {
  themeColor: "#07080a",
  colorScheme: "dark",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="tr" suppressHydrationWarning>
      <body className="relative font-sans antialiased">
        <div className="app-backdrop" aria-hidden />
        <div className="grain" aria-hidden />
        {children}
      </body>
    </html>
  );
}
