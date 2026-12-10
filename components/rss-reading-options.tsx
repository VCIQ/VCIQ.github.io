"use client";

import { useState } from "react";
import { ArrowUpRight, Copy, Check } from "lucide-react";
import { licensedRssReadingAlternate } from "@/lib/rss-verified-reading-alternates";
import styles from "./rss-reading-options.module.css";

type RssReadingOptionsProps = {
  id: string;
  title: string;
  publisher: string;
  originalHref: string;
};

/**
 * Keep the actual WeChat origin visible even if WeChat blocks browsers.
 * Offer a verified third-party licensed edition only when explicitly reviewed.
 */
export function RssReadingOptions({ id, title, publisher, originalHref }: RssReadingOptionsProps) {
  const [copyStatus, setCopyStatus] = useState<"idle" | "copied" | "failed">("idle");
  const alternate = licensedRssReadingAlternate({ id, title, publisher });

  const copyWechatLink = async () => {
    try {
      if (!navigator.clipboard?.writeText) throw new Error("Clipboard unavailable");
      await navigator.clipboard.writeText(originalHref);
      setCopyStatus("copied");
    } catch {
      setCopyStatus("failed");
    }
  };

  return (
    <>
      {alternate ? (
        <a
          href={alternate.href}
          target="_blank"
          rel="noopener noreferrer"
          className={styles.licensedLink}
          title={alternate.evidence}
          data-rss-reading-alternate="licensed-republication"
        >
          {alternate.label} <ArrowUpRight size={12} aria-hidden="true" />
        </a>
      ) : null}
      <button
        type="button"
        className={styles.copyButton}
        onClick={() => void copyWechatLink()}
        aria-label={copyStatus === "copied" ? "已复制微信原文链接" : "复制微信原文链接，以便在微信客户端打开"}
      >
        {copyStatus === "copied"
          ? <Check size={12} aria-hidden="true" />
          : <Copy size={12} aria-hidden="true" />}
        {copyStatus === "copied" ? "已复制原文" : "复制微信链接"}
      </button>
      {copyStatus === "failed" ? (
        <span className={styles.copyError} role="status">复制失败，请手动复制微信原文链接。</span>
      ) : null}
    </>
  );
}
