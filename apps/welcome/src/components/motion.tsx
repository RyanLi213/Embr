"use client";

import { useEffect } from "react";

/**
 * Brings the page's scroll scenes to life. The page is complete without it:
 * everything shows in its finished state until this runs, and it never runs
 * when the device asks for reduced motion.
 *
 * It only measures and writes a few values; the CSS in globals.css decides
 * what moves (only movement and fading, see docs/design.md):
 * - `[data-reveal]` gets `data-in` once it reaches the screen
 * - `[data-scene]` gets `--p`, how far through it you've scrolled (0 to 1)
 * - with `data-steps`, its `[data-at]` children get `data-pos` (before,
 *   current or after) and `data-picked`, and the scene gets `data-step`
 * - its `[data-track]` child gets `--shift`, how far to slide sideways (px)
 * - `[data-lit]` gets `--lit`, how close it is to the middle of the screen
 */
export function Motion() {
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const root = document.documentElement;
    root.dataset.motion = "ready";

    const reveals = document.querySelectorAll<HTMLElement>("[data-reveal]");
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          entry.target.setAttribute("data-in", "");
          observer.unobserve(entry.target);
        }
      },
      { rootMargin: "0px 0px -12% 0px" },
    );
    reveals.forEach((element) => observer.observe(element));

    const scenes = [...document.querySelectorAll<HTMLElement>("[data-scene]")];
    const lit = [...document.querySelectorAll<HTMLElement>("[data-lit]")];

    let frame = 0;
    const update = () => {
      frame = 0;
      const viewport = window.innerHeight;

      // Measure everything first, then write, so the browser lays out once
      const sceneSizes = scenes.map((scene) => {
        const rect = scene.getBoundingClientRect();
        const track = scene.querySelector<HTMLElement>("[data-track]");
        const travel = rect.height - viewport;
        return {
          progress: travel > 0 ? clamp(-rect.top / travel) : 0,
          trackDistance: track ? Math.max(0, track.scrollWidth - scene.clientWidth) : 0,
        };
      });
      const litAmounts = lit.map((element) => {
        const rect = element.getBoundingClientRect();
        const fromMiddle = Math.abs(rect.top + rect.height / 2 - viewport / 2);
        return 1 - clamp(fromMiddle / (viewport * 0.42));
      });

      scenes.forEach((scene, index) => {
        const { progress, trackDistance } = sceneSizes[index];
        scene.style.setProperty("--p", progress.toFixed(4));
        const steps = Number(scene.dataset.steps);
        if (steps) updateSteps(scene, progress, steps);
        const track = scene.querySelector<HTMLElement>("[data-track]");
        track?.style.setProperty("--shift", (progress * trackDistance).toFixed(1));
      });
      lit.forEach((element, index) => {
        element.style.setProperty("--lit", litAmounts[index].toFixed(3));
      });
    };
    const requestUpdate = () => {
      if (!frame) frame = requestAnimationFrame(update);
    };

    update();
    window.addEventListener("scroll", requestUpdate, { passive: true });
    window.addEventListener("resize", requestUpdate);
    return () => {
      window.removeEventListener("scroll", requestUpdate);
      window.removeEventListener("resize", requestUpdate);
      cancelAnimationFrame(frame);
      observer.disconnect();
      delete root.dataset.motion;
    };
  }, []);

  return null;
}

/**
 * Splits a scene into equal steps. `--pos` is the position in steps (0 to
 * steps) and `--step-p` how far through the current step (0 to 1). An
 * answer counts as picked a third of the way through its own step.
 */
function updateSteps(scene: HTMLElement, progress: number, steps: number) {
  const position = Math.min(progress * steps, steps - 0.0001);
  const current = Math.floor(position);
  const withinStep = position - current;

  scene.style.setProperty("--pos", position.toFixed(4));
  scene.style.setProperty("--step-p", withinStep.toFixed(4));
  setData(scene, "step", String(current));

  for (const element of scene.querySelectorAll<HTMLElement>("[data-at]")) {
    const at = Number(element.dataset.at);
    setData(element, "pos", at < current ? "before" : at > current ? "after" : "current");
    const picked = at < current || (at === current && withinStep >= 0.33);
    setData(element, "picked", picked ? "true" : undefined);
  }
}

/** Changes a data attribute only when its value changes, to spare the browser work */
function setData(element: HTMLElement, key: string, value: string | undefined) {
  if (element.dataset[key] === value) return;
  if (value === undefined) delete element.dataset[key];
  else element.dataset[key] = value;
}

function clamp(value: number) {
  return Math.min(1, Math.max(0, value));
}
