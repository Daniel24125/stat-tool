"use client";

import { useRef } from "react";
import { Button } from "@/components/ui";

/** Button that opens a confirmation dialog before submitting its parent form (destructive actions). */
export function ConfirmSubmit({ message, title = "Are you sure?", confirmLabel, children }: {
  message: string; title?: string; confirmLabel?: string; children: React.ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <Button variant="danger" type="button" onClick={() => dialog.current?.showModal()}>{children}</Button>
      <dialog
        ref={dialog}
        aria-labelledby="cs-title"
        className="m-auto w-[min(420px,calc(100vw-2rem))] rounded-[14px] border border-rule bg-white p-0 text-ink shadow-[0_24px_64px_-24px_rgba(19,35,42,.45)] backdrop:bg-ink/40"
        onClick={(e) => { if (e.target === dialog.current) dialog.current?.close(); }}
      >
        <div className="px-6 pb-2 pt-6">
          <h2 id="cs-title" className="font-serif text-xl">{title}</h2>
          <p className="mt-2 text-sm text-slate-600">{message}</p>
        </div>
        <div className="flex justify-end gap-2 px-6 pb-5 pt-4">
          <Button type="button" variant="secondary" autoFocus onClick={() => dialog.current?.close()}>Cancel</Button>
          <Button type="submit" variant="danger">{confirmLabel ?? children}</Button>
        </div>
      </dialog>
    </>
  );
}
