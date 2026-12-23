import type { Metadata, Viewport } from "next";
import { Hind_Siliguri, Tiro_Bangla } from "next/font/google";

import "./globals.css";

// Both families were drawn for Bangla and Latin together, so a question typed
// in Bangla looks as much at home as one typed in English.
const hind = Hind_Siliguri({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-hind",
});
const tiro = Tiro_Bangla({
  subsets: ["latin"],
  weight: "400",
  style: ["normal", "italic"],
  variable: "--font-tiro",
});

const DESCRIPTION =
  "Ask questions about the Constitution of Bangladesh and get answers that cite the articles they rely on.";

export const metadata: Metadata = {
  title: { default: "ConstiChat", template: "%s | ConstiChat" }, // "Documents | ConstiChat"
  description: DESCRIPTION,
  applicationName: "ConstiChat",
  openGraph: { type: "website", siteName: "ConstiChat", title: "ConstiChat", description: DESCRIPTION },
  twitter: { card: "summary", title: "ConstiChat", description: DESCRIPTION },
};

// The browser's own bar takes the colour of the indigo header.
export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#1f2a4d" },
    { media: "(prefers-color-scheme: dark)", color: "#141d3d" },
  ],
};

// Runs before the first paint: use the saved theme ("light" or "dark"), or
// else follow the system, also when the system changes later. Without it the
// page would flash light before switching to dark.
const THEME_SCRIPT = `(function(){try{var m=matchMedia("(prefers-color-scheme: dark)");function a(){var t=localStorage.getItem("theme");document.documentElement.classList.toggle("dark",t?t==="dark":m.matches)}a();m.addEventListener("change",a)}catch(e){}})()`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // suppressHydrationWarning: the script above may add class="dark" before React loads.
    <html lang="en" className={`${hind.variable} ${tiro.variable} antialiased`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        {/* For keyboard users: jump past the header. Each page's <main> has id="main". */}
        <a
          href="#main"
          className="sr-only rounded-md bg-card px-4 py-2 text-sm font-semibold text-foreground focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:outline-2 focus:outline-offset-2 focus:outline-turmeric"
        >
          Skip to content
        </a>
        {children}
      </body>
    </html>
  );
}
