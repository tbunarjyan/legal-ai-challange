"use client";

import type React from "react";
import {
  type Id,
  ToastContainer,
  type ToastContainerProps,
  type ToastOptions,
  toast,
} from "react-toastify";
import "react-toastify/dist/ReactToastify.css";

/**
 * Reusable notification (toast) layer for the app.
 *
 * Two pieces:
 *
 *  - `<NotificationProvider />` — mount this once near the root (see
 *    `app/layout.tsx`). It renders the `react-toastify` container and
 *    accepts the same props as `ToastContainer`, so callers can override
 *    position/theme/timing per app or per page.
 *  - `notify` — an imperative helper usable from any client component or
 *    event handler (e.g. after a save request resolves). Call
 *    `notify.success("Saved")` / `notify.error(...)` etc., or
 *    `notify.show({ type, message, title })` for full control.
 */

export type NotificationType = "success" | "error" | "info" | "warning";

export interface NotificationProps {
  /** Body text (or any node) shown in the toast. */
  message: React.ReactNode;
  /** Visual variant. Defaults to `"info"`. */
  type?: NotificationType;
  /** Optional bold heading rendered above the message. */
  title?: string;
  /** Auto-dismiss delay in ms. `false` keeps it open until dismissed. */
  duration?: number | false;
  /** Escape hatch for any other `react-toastify` option. */
  options?: ToastOptions;
}

const DEFAULT_DURATION = 4000;

function NotificationBody({
  title,
  message,
}: {
  title?: string;
  message: React.ReactNode;
}) {
  if (!title) return <>{message}</>;
  return (
    <div className="flex flex-col gap-0.5">
      <span className="font-semibold text-foreground">{title}</span>
      <span className="text-muted-foreground text-sm">{message}</span>
    </div>
  );
}

/** Fire a notification with full control over its props. Returns the toast id. */
function show({
  message,
  type = "info",
  title,
  duration,
  options,
}: NotificationProps): Id {
  return toast(<NotificationBody title={title} message={message} />, {
    type,
    autoClose: duration === undefined ? DEFAULT_DURATION : duration,
    ...options,
  });
}

type ShortcutProps = Omit<NotificationProps, "message" | "type">;

function shortcut(type: NotificationType) {
  return (message: React.ReactNode, props: ShortcutProps = {}): Id =>
    show({ ...props, message, type });
}

/**
 * Imperative notification API.
 *
 * @example
 * notify.success("Changes saved");
 * notify.error("Failed to save", { title: "Save failed" });
 * notify.show({ type: "info", title: "Heads up", message: "…" });
 */
export const notify = {
  show,
  success: shortcut("success"),
  error: shortcut("error"),
  info: shortcut("info"),
  warning: shortcut("warning"),
};

/**
 * Mounts the toast container. Place once in the root layout. Defaults are
 * branded/sensible; override via props where needed.
 */
export function NotificationProvider(props: ToastContainerProps) {
  return (
    <ToastContainer
      position="bottom-right"
      autoClose={DEFAULT_DURATION}
      newestOnTop
      closeOnClick
      pauseOnHover
      draggable
      theme="light"
      {...props}
    />
  );
}
