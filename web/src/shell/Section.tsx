import type { ReactNode, Ref } from "react";

type Props = { title: string; heading?: Ref<HTMLHeadingElement>; children: ReactNode };

// one part of the settings: its name on the left and what it does on the right
export function Section({ title, heading, children }: Props) {
  return (
    <section aria-label={title}>
      <h2 ref={heading} tabIndex={-1}>
        {title}
      </h2>
      <div>{children}</div>
    </section>
  );
}
