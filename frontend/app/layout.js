import "./globals.css";

export const metadata = {
  title: "BolKhata · बोलखाता",
  description: "Hands-free voice khata for kirana shops. Bolo, aur khata likh jaayega.",
  manifest: "/manifest.webmanifest",
  icons: { icon: "/icon-192.png", apple: "/icon-192.png" },
};

export const viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#0f5132",
};

export default function RootLayout({ children }) {
  return (
    <html lang="hi">
      <body>{children}</body>
    </html>
  );
}
