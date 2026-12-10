"use client";

import { licensedRssReadingAlternate } from "@/lib/rss-verified-reading-alternates";
import styles from "./rss-reading-options.module.css";

/** Only link to an explicitly verified licensed edition; never replace the original. */
export function RssReadingOptions({ id, title, publisher }: {
  id: string;
  title: string;
  publisher: string;
}) {
  const alternate = licensedRssReadingAlternate({ id, title, publisher });
  if (!alternate) return null;
  return (
    <a
      href={alternate.href}
      target="_blank"
      rel="noopener noreferrer"
      className={styles.licensedLink}
      title={alternate.evidence}
      data-rss-reading-alternate="licensed-republication"
    >
      {alternate.label}
    </a>
  );
}
