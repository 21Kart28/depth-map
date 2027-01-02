import { type ReactNode, useEffect, useId, useRef } from "react";

type Props = { title: string; onClose: () => void; children: ReactNode };

export function Dialog({ title, onClose, children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const id = useId();

  useEffect(() => dialog.current!.showModal(), []);

  return (
    <dialog ref={dialog} aria-labelledby={id} onClose={onClose}>
      <h2 id={id}>{title}</h2>
      {children}
      {/* last, so that the focus starts in what the dialog is for */}
      <button type="button" className="quiet close" onClick={() => dialog.current!.close()}>
        Close
      </button>
    </dialog>
  );
}
