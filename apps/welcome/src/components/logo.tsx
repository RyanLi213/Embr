import Link from "next/link";

/**
 * Embr's logo, as in the web app: a little flame holding an "e", then the
 * name. The flame pops in when the page opens. Screen readers read the
 * visible word "embr" (the flame is decoration).
 */
export function Logo() {
  return (
    <Link href="/" className="logo">
      <span aria-hidden className="logo-flame">
        e
      </span>
      <span>embr</span>
    </Link>
  );
}
