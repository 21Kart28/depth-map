import { type ReactNode, useState } from "react";
import { CRISIS } from "../crisis";
import { CallButtons, CrisisLines } from "../SafeReply";
import { Dialog } from "./Dialog";

type Props = { className?: string; children?: ReactNode };

// on every screen. The list is in the page, so it opens while the server sleeps
export function CrisisButton({ className = "outlined small", children = "Crisis lines" }: Props) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className={className} onClick={() => setOpen(true)}>
        {children}
      </button>
      {open && (
        <Dialog title="Crisis lines" onClose={() => setOpen(false)}>
          <CallButtons />
          <CrisisLines help={CRISIS} />
        </Dialog>
      )}
    </>
  );
}
