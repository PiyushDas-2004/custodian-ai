"use client";

import {
  AlertCircle,
  Check,
  ChevronLeft,
  ChevronRight,
  Inbox,
} from "lucide-react";
import type { ReactNode } from "react";
import { label } from "@/lib/api";

export function Badge({
  value,
}: {
  value: string | number | null | undefined;
}) {
  const key = String(value ?? "").toLowerCase();
  const tone = [
    "paid",
    "healthy",
    "enabled",
    "active",
    "complete",
    "low",
    "approved",
    "ok",
  ].includes(key)
    ? "good"
    : [
          "blocked",
          "failed",
          "rejected",
          "high",
          "critical",
          "stopped",
          "error",
        ].includes(key)
      ? "bad"
      : [
            "awaiting_approval",
            "medium",
            "needs_information",
            "pending",
            "warning",
            "escalated",
          ].includes(key)
        ? "warn"
        : "neutral";
  return (
    <span className={"badge " + tone}>
      <span aria-hidden="true" />
      {label(value)}
    </span>
  );
}

export function Empty({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <span className="empty-icon">
        <Inbox size={20} aria-hidden="true" />
      </span>
      <strong>{title}</strong>
      {children && <p>{children}</p>}
    </div>
  );
}

export function ErrorMessage({ error }: { error: Error | null }) {
  return error ? (
    <div className="error-box" role="alert">
      <AlertCircle size={18} aria-hidden="true" />
      {error.message}
    </div>
  ) : null;
}

export function Loading() {
  return (
    <div className="loading-region" role="status">
      <span className="spinner" /> Loading workspace data
    </div>
  );
}

export function Toast({ message }: { message: string }) {
  return (
    <div className="toast" role="status">
      <Check size={18} aria-hidden="true" />
      {message}
    </div>
  );
}

export function Pagination({
  page,
  size,
  total,
  onChange,
}: {
  page: number;
  size: number;
  total: number;
  onChange: (page: number) => void;
}) {
  return (
    <nav className="pagination" aria-label="Pagination">
      <span>
        {total ? page * size + 1 : 0}–{Math.min((page + 1) * size, total)} of{" "}
        {total}
      </span>
      <button
        className="icon-button"
        aria-label="Previous page"
        onClick={() => onChange(page - 1)}
        disabled={page === 0}
      >
        <ChevronLeft size={17} />
      </button>
      <button
        className="icon-button"
        aria-label="Next page"
        onClick={() => onChange(page + 1)}
        disabled={(page + 1) * size >= total}
      >
        <ChevronRight size={17} />
      </button>
    </nav>
  );
}

export function Section({
  title,
  note,
  children,
  action,
}: {
  title: string;
  note?: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <section className="panel">
      <header className="panel-title">
        <div>
          <h2>{title}</h2>
          {note && <p>{note}</p>}
        </div>
        {action}
      </header>
      {children}
    </section>
  );
}
