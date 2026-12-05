import { Band } from "@/components/band";
import { CheckInScene } from "@/components/check-in-scene";
import { Closing, Footer } from "@/components/closing";
import { ComingNext } from "@/components/coming-next";
import { Hero } from "@/components/hero";
import { Logo } from "@/components/logo";
import { MonthScene } from "@/components/month-scene";
import { Motion } from "@/components/motion";
import { TryEmbr } from "@/components/try-embr";
import { WeekScene } from "@/components/week-scene";

/**
 * Embr's welcome page: explains what Embr does and where it's going. An
 * experiment, kept apart from the web app (apps/web) until Ryan decides.
 */
export default function WelcomePage() {
  return (
    <>
      <header className="site-header">
        <div className="container-x flex h-[72px] items-center justify-between">
          <Logo />
          <TryEmbr size="small" />
        </div>
      </header>
      <main>
        <Hero />
        <CheckInScene />
        <Band />
        <MonthScene />
        <WeekScene />
        <ComingNext />
        <Closing />
      </main>
      <Footer />
      <Motion />
    </>
  );
}
