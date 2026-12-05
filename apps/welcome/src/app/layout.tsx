import type { Metadata } from "next";
import { Caprasimo, Nunito } from "next/font/google";
import "./globals.css";

// Headings: Caprasimo, a soft, heavy serif. Everything else: Nunito, Embr's
// brand font. next/font downloads both when the app is built and serves them
// from this site, so visitors' browsers never contact Google.
const caprasimo = Caprasimo({ variable: "--font-caprasimo", weight: "400", subsets: ["latin"] });
const nunito = Nunito({ variable: "--font-nunito", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Embr: a daily companion for living with arthritis",
  description:
    "Check in once a day in a few words. Embr turns your days into a picture you and your doctor can see.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${caprasimo.variable} ${nunito.variable} antialiased`}>
      <body>{children}</body>
    </html>
  );
}
