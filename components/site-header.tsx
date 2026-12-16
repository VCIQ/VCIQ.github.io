"use client";

import { Bookmark, Bot, Menu, Search, Settings, X } from "lucide-react";
import Link from "next/link";
import { useState, type ReactNode } from "react";

const navItems = [
  ["研究首页", "/"],
  ["科技研究", "/technologies"],
  ["项目档案", "/innovation-capital"],
  ["研究简报", "/reports"],
  ["人物库", "/people"],
  ["公司库", "/companies"],
  ["核心信源", "/sources"],
];

const TRACKING_ADMIN_URL = "https://vciq-tracking-console.pages.dev/";

export function SiteHeader({ status }: { status: ReactNode }) {
  const [open, setOpen] = useState(false);

  return (
    <header className="site-header">
      <div className="header-inner">
        <Link className="brand" href="/" aria-label="丽泽路1号首页">
          <span className="brand-mark">LZ</span>
          <span>
            <strong>丽泽路1号</strong>
            <small>一级市场科技研究</small>
          </span>
        </Link>

        <nav id="site-main-nav" className={open ? "main-nav is-open" : "main-nav"} aria-label="主导航">
          {navItems.map(([label, href], index) => (
            <Link href={href} key={href} onClick={() => setOpen(false)}>
              <span>{String(index + 1).padStart(2, "0")}</span>
              {label}
            </Link>
          ))}
          <Link className="mobile-nav-utility" href="/search" onClick={() => setOpen(false)}>
            <span>08</span>
            全局搜索
          </Link>
          <a
            className="mobile-nav-utility"
            href={TRACKING_ADMIN_URL}
            onClick={() => setOpen(false)}
          >
            <span>09</span>
            追踪管理台
          </a>
        </nav>

        <div className="header-actions">
          {status}
          <Link className="icon-button" href="/research-agent" aria-label="研究助手" title="研究助手">
            <Bot size={18} />
          </Link>
          <Link className="icon-button" href="/favorites" aria-label="收藏" title="收藏">
            <Bookmark size={18} />
          </Link>
          <a
            className="icon-button desktop-utility-action"
            href={TRACKING_ADMIN_URL}
            aria-label="追踪管理台"
            title="追踪管理台"
          >
            <Settings size={18} />
          </a>
          <Link
            className="icon-button desktop-utility-action"
            href="/search"
            aria-label="全局搜索"
            title="全局搜索"
          >
            <Search size={18} />
          </Link>
          <button type="button" className="icon-button mobile-menu" onClick={() => setOpen(!open)}
            aria-controls="site-main-nav" aria-expanded={open} aria-label={open ? "收起导航" : "展开导航"}>
            {open ? <X size={19} /> : <Menu size={19} />}
          </button>
        </div>
      </div>
    </header>
  );
}
