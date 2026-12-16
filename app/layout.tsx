import "@fontsource/gaegu/latin-700.css";
import "@fontsource-variable/dm-sans/index.css";
import "./globals.css";
import "./album.css";
import "./review.css";
import "./downloads.css";
import type { ReactNode } from "react";

export const metadata = { title: "Remi · Find your memories" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
