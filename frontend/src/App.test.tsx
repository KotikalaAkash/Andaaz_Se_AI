import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const mockSuccessResponse = {
  recipe: {
    title: "Grandmother's Masala Chai",
    description: "Traditional spiced tea.",
    cuisine_or_language: "Hindi",
    ingredients: [
      {
        name: "Water",
        quantity: "1",
        unit: "cup",
        original_expression: "1 cup",
        is_unspecified: false,
        notes: null,
      },
      {
        name: "Cardamom",
        quantity: null,
        unit: null,
        original_expression: "thoda sa",
        is_unspecified: true,
        notes: null,
      },
    ],
    steps: [
      {
        step_number: 1,
        instruction: "Boil water with crushed cardamom.",
        estimated_stage: "Boiling",
        visual_cue: "Steam rising from pot",
        timestamps: [2.0, 5.0],
        evidence_sources: ["audio", "visual"],
        confidence: "high",
        ambiguity: null,
      },
    ],
    uncertainties: {
      missing_quantities: ["Cardamom: 'thoda sa'"],
      ambiguous_instructions: ["Simmer until fragrant"],
      unsupported_visual_claims: [],
      clarification_questions: ["How many cardamom pods?"],
    },
    ai_suggestions: [],
  },
  transcript_segments: [
    { start: 2.0, end: 5.0, text: "Boil water and add thoda sa cardamom." },
  ],
  visual_observations: [],
  evidence_references: [],
  warnings: [],
  metadata: {
    job_id: "job123",
    media_type: "video",
    duration_seconds: 12.0,
    detected_language: "en",
    frames_analyzed: 2,
    mode: "multimodal",
    storage_backend: "local",
  },
};

describe("Andaaz Se AI App", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders upload component and header", () => {
    render(<App />);
    expect(screen.getByText("Andaaz Se AI")).toBeInTheDocument();
    expect(screen.getByText("Upload Cooking Recording")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Upload & Process/i })).toBeDisabled();
  });

  it("rejects unsupported file types", () => {
    render(<App />);
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    const badFile = new File(["hello"], "notes.txt", { type: "text/plain" });
    fireEvent.change(input, { target: { files: [badFile] } });
    expect(screen.getByRole("alert")).toHaveTextContent(/Unsupported file format/i);
  });

  it("accepts valid file selection", () => {
    render(<App />);
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    const goodFile = new File(["audio"], "chai.mp3", { type: "audio/mpeg" });
    fireEvent.change(input, { target: { files: [goodFile] } });
    expect(screen.getByText("chai.mp3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Upload & Process/i })).toBeEnabled();
  });

  it("shows processing state and renders recipe + uncertainty panel on success", async () => {
    let resolveFetch!: (value: Response) => void;
    const fetchPromise = new Promise<Response>((resolve) => {
      resolveFetch = resolve;
    });
    vi.stubGlobal("fetch", vi.fn(() => fetchPromise));

    render(<App />);
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["video"], "chai.mp4", { type: "video/mp4" });
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: /Upload & Process/i }));

    expect(screen.getByText("Processing Pipeline")).toBeInTheDocument();
    expect(screen.getByText("Uploading recording")).toBeInTheDocument();

    resolveFetch({
      ok: true,
      json: async () => mockSuccessResponse,
    } as Response);

    await waitFor(() => {
      expect(screen.getByText("Grandmother's Masala Chai")).toBeInTheDocument();
    });

    expect(screen.getByText("Water")).toBeInTheDocument();
    expect(screen.getByText("1 cup")).toBeInTheDocument();
    expect(screen.getByText("Cardamom")).toBeInTheDocument();
    expect(screen.getByText(/As required \("thoda sa"\)/i)).toBeInTheDocument();
    expect(screen.getByText("Boil water with crushed cardamom.")).toBeInTheDocument();
    expect(screen.getByText("Uncertainties & Missing Information")).toBeInTheDocument();
    expect(screen.getByText("Cardamom: 'thoda sa'")).toBeInTheDocument();
    expect(screen.getByText("How many cardamom pods?")).toBeInTheDocument();
  });

  it("renders error state on API failure", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 400,
        json: async () => ({ detail: "Corrupted or unreadable media file." }),
      } as Response)
    );

    render(<App />);
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["bad"], "bad.mp4", { type: "video/mp4" });
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: /Upload & Process/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Corrupted or unreadable media file.");
    });
  });
});
