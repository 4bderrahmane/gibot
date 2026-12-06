/**
 * The backend can serve different document collections (see `make serve-school` and
 * `make serve-practice`). They are told apart by APP_NAME, reported in /api/v1/health.
 */

export interface Suggestion {
  tag: string;
  prompt: string;
}

export interface CollectionInfo {
  /** Short notice shown under the top bar */
  notice: string;
  suggestions: Suggestion[];
}

const SAMPLE_DEMO: CollectionInfo = {
  notice:
    "English demo · Sample documents include fictional policies. Check official school notices before acting.",
  suggestions: [
    {
      tag: "Programs & tracks",
      prompt:
        "What engineering tracks (filieres) are offered at ENSA Berrechid, and how do students get admitted?",
    },
    {
      tag: "Internships & PFE",
      prompt:
        "What are the PFE internship duration requirements, submission dossier items, and contact email?",
    },
    {
      tag: "Grading & rattrapage",
      prompt:
        "What score out of 20 is needed to validate a module in API vs. the Engineering Cycle, and how does Rattrapage work?",
    },
    {
      tag: "Out-of-scope test",
      prompt: "What are the MCAT admission requirements for the ENSA Berrechid Medical School?",
    },
  ],
};

const COLLECTIONS: Record<string, CollectionInfo> = {
  "ENSAB public archive": {
    notice:
      "Public school archive · Answers in English. Check the academic year and original document, especially for schedules.",
    suggestions: [
      {
        tag: "Computer engineering",
        prompt: "Which semester covers operating systems and Unix in computer engineering?",
      },
      { tag: "Student affairs", prompt: "What is the student affairs office email?" },
      {
        tag: "Academic calendar",
        prompt: "When are engineering cycle resits in the 2026-2027 academic calendar?",
      },
      { tag: "Research", prompt: "Which research laboratories are there?" },
    ],
  },
  "Fictional practice": {
    notice: "Fictional practice only · All policies, dates and contacts in this collection are invented.",
    suggestions: [
      {
        tag: "Internships",
        prompt: "How long is the placement and when is the June defence report due?",
      },
      { tag: "Travel grants", prompt: "How did the travel grant change from 2025-26 to 2026-27?" },
      { tag: "Grading", prompt: "Can I pass with 18 in coursework and 5 on the exam?" },
      { tag: "Library", prompt: "What is the exact daily overdue fine?" },
    ],
  },
};

export function collectionFor(appName: string | undefined): CollectionInfo {
  return (appName && COLLECTIONS[appName]) || SAMPLE_DEMO;
}
