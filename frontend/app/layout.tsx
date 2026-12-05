import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "MatterWeave | Simulation workbench",
  description:
    "Particle simulations, recorded dynamics and scientific evidence.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <head>
        <meta
          name="workbench-token"
          content="__TOKEN__"
          suppressHydrationWarning
        />
      </head>
      <body>{children}</body>
    </html>
  );
}
