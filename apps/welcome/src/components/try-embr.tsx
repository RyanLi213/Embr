import { TRY_EMBR_URL } from "@/lib/links";

/** The page's one action: opens the web app's check-in */
export function TryEmbr({ size = "large" }: { size?: "small" | "large" }) {
  return (
    <a href={TRY_EMBR_URL} className={size === "small" ? "button button-small" : "button"}>
      <span className="button-label">Try Embr</span>
    </a>
  );
}
