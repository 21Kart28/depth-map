import type { CrisisHelp } from "./api";

export const IN_DANGER =
  "In the US, call 911 if you are in danger right now, or call or text 988 at any hour.";

// for the one line under a question
export const IN_DANGER_SHORT = "In danger, call 911, or call or text 988.";

// src/depthmap/data/crisis_resources.json word for word, which Crisis.test.tsx checks. It is in the
// page so that it shows while the server sleeps
export const CRISIS: CrisisHelp = {
  emergency: "If you are in danger right now, call 911.",
  resources_intro: "You can reach a person at any hour of the day:",
  resources: [
    {
      name: "988 Suicide & Crisis Lifeline",
      contact: "call or text 988, or chat at 988lifeline.org",
    },
    { name: "Crisis Text Line", contact: "text HOME to 741741" },
    {
      name: "National Domestic Violence Hotline",
      contact: "call 1-800-799-7233 or text START to 88788",
    },
    {
      name: "Childhelp National Child Abuse Hotline",
      contact: "call or text 1-800-422-4453",
    },
    {
      name: "Outside the US",
      contact: "call your local emergency number, or find a crisis line at findahelpline.com",
    },
  ],
};
