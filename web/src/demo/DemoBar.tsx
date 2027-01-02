import "./demo.css";
import { CrisisButton } from "../shell/Crisis";
import type { DemoSide } from "./address";
import { useDemo } from "./useWorld";

type Props = {
  side: DemoSide;
  // the client whose page is open, who is the other side of the switch
  client: string;
  onSide: (side: DemoSide) => void;
};

// above both sides of the demo: whose eyes the visitor looks through, and that nobody here is real
export function DemoBar({ side, client, onSide }: Props) {
  const { world, isStarting } = useDemo()!;
  return (
    <div className="demo-bar">
      <div className="switch" role="group" aria-label="Viewing as">
        <span aria-hidden="true">Viewing as</span>
        <button type="button" aria-pressed={side === "therapist"} onClick={() => onSide("therapist")}>
          {world.therapist}
        </button>
        <button type="button" aria-pressed={side === "client"} onClick={() => onSide("client")}>
          {client}
        </button>
      </div>
      <p className="note">Demo. All people and answers are made up.</p>
      <div className="demo-ways">
        <CrisisButton className="quiet small" />
        <a href="#">Leave the demo</a>
      </div>
      <p role="status" className="starting">
        {isStarting && "Starting the server. This can take a minute. You can keep reading."}
      </p>
    </div>
  );
}
