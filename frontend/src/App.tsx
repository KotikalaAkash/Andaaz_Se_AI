import React, { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Download,
  Eye,
  FileAudio,
  Loader2,
  Mic,
  Upload,
  Utensils,
} from "lucide-react";
import { ProcessRecipeResponse } from "./types";

const ALLOWED_EXTENSIONS = [".mp4", ".mov", ".mp3", ".wav", ".m4a"];
const MAX_SIZE_BYTES = 100 * 1024 * 1024;

type ProcessingStage =
  | "idle"
  | "uploading"
  | "extracting_audio"
  | "transcribing"
  | "analyzing_frames"
  | "generating_recipe"
  | "completed";

const STAGE_LABELS: Record<Exclude<ProcessingStage, "idle">, string> = {
  uploading: "Uploading recording",
  extracting_audio: "Extracting audio",
  transcribing: "Transcribing speech",
  analyzing_frames: "Analyzing video frames",
  generating_recipe: "Generating recipe",
  completed: "Completed",
};

function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

export default function App() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [stage, setStage] = useState<ProcessingStage>("idle");
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ProcessRecipeResponse | null>(null);
  const [transcriptOpen, setTranscriptOpen] = useState(false);

  const validateAndSelectFile = (file: File | null) => {
    setError(null);
    if (!file) return;

    const lower = file.name.toLowerCase();
    const hasValidExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
    if (!hasValidExt) {
      setSelectedFile(null);
      setError(`Unsupported file format. Allowed: ${ALLOWED_EXTENSIONS.join(", ")}`);
      return;
    }

    if (file.size > MAX_SIZE_BYTES) {
      setSelectedFile(null);
      setError("File exceeds maximum allowed size of 100 MB.");
      return;
    }

    setSelectedFile(file);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer.files?.[0] ?? null;
    validateAndSelectFile(file);
  };

  const handleProcess = async () => {
    if (!selectedFile) return;
    setError(null);
    setResult(null);
    setStage("uploading");

    const formData = new FormData();
    formData.append("file", selectedFile);

    const timers: number[] = [];
    timers.push(window.setTimeout(() => setStage("extracting_audio"), 1200));
    timers.push(window.setTimeout(() => setStage("transcribing"), 2800));
    timers.push(window.setTimeout(() => setStage("analyzing_frames"), 4800));
    timers.push(window.setTimeout(() => setStage("generating_recipe"), 7000));

    try {
      const apiBase = import.meta.env.VITE_API_BASE_URL || "";
      const response = await fetch(`${apiBase}/api/recipes/process`, {
        method: "POST",
        body: formData,
      });

      timers.forEach((id) => clearTimeout(id));

      if (!response.ok) {
        let detail = `Processing failed (${response.status})`;
        try {
          const errJson = await response.json();
          if (errJson?.detail) detail = errJson.detail;
        } catch {
          // ignore JSON parse error
        }
        throw new Error(detail);
      }

      const data: ProcessRecipeResponse = await response.json();
      setResult(data);
      setStage("completed");
    } catch (err) {
      timers.forEach((id) => clearTimeout(id));
      setStage("idle");
      setError(err instanceof Error ? err.message : "An unexpected error occurred.");
    }
  };

  const isProcessing = stage !== "idle" && stage !== "completed";

  return (
    <div className="min-h-screen bg-stone-50 text-stone-900">
      {/* Section 1: Header */}
      <header className="border-b border-stone-200 bg-white">
        <div className="mx-auto flex max-w-4xl items-center justify-between px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-amber-600 text-white">
              <Utensils className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-lg font-semibold tracking-tight text-stone-900">
                Andaaz Se AI
              </h1>
              <p className="text-xs text-stone-500">
                Preserving traditional cooking knowledge with multimodal evidence fusion
              </p>
            </div>
          </div>
          <nav className="flex items-center gap-4 text-sm text-stone-600">
            <a href="#upload" className="hover:text-stone-900">
              Upload
            </a>
            {result && (
              <a href="#recipe" className="hover:text-stone-900">
                Recipe
              </a>
            )}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-4xl space-y-6 px-4 py-8 sm:px-6">
        {/* Section 2: Recording upload */}
        <section id="upload" className="rounded-xl border border-stone-200 bg-white p-6 shadow-xs">
          <h2 className="text-base font-semibold text-stone-900">Upload Cooking Recording</h2>
          <p className="mt-1 text-sm text-stone-500">
            Supported formats: MP4, MOV, MP3, WAV, M4A · Max duration: 30 min (1800s) · Max size: 100 MB
          </p>

          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            className={`mt-4 flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-8 text-center transition-colors ${
              dragActive
                ? "border-amber-500 bg-amber-50/50"
                : "border-stone-300 bg-stone-50/50 hover:border-stone-400"
            }`}
          >
            <Upload className="h-8 w-8 text-stone-400" />
            <p className="mt-2 text-sm font-medium text-stone-700">
              Drag and drop your audio or video file here
            </p>
            <label className="mt-3 cursor-pointer rounded-md bg-white px-3.5 py-2 text-sm font-medium text-stone-700 shadow-xs ring-1 ring-stone-300 hover:bg-stone-50">
              Choose file
              <input
                type="file"
                accept=".mp4,.mov,.mp3,.wav,.m4a"
                className="sr-only"
                onChange={(e) => validateAndSelectFile(e.target.files?.[0] ?? null)}
              />
            </label>

            {selectedFile && (
              <div className="mt-4 flex items-center gap-2 rounded-md bg-amber-50 px-3 py-1.5 text-sm text-amber-900">
                <FileAudio className="h-4 w-4 shrink-0" />
                <span className="font-medium">{selectedFile.name}</span>
                <span className="text-xs text-amber-700">
                  ({(selectedFile.size / (1024 * 1024)).toFixed(2)} MB)
                </span>
              </div>
            )}
          </div>

          {error && (
            <div
              role="alert"
              className="mt-4 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div className="mt-4 flex justify-end">
            <button
              type="button"
              disabled={!selectedFile || isProcessing}
              onClick={handleProcess}
              className="inline-flex items-center gap-2 rounded-lg bg-amber-600 px-4 py-2 text-sm font-medium text-white hover:bg-amber-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isProcessing && <Loader2 className="h-4 w-4 animate-spin" />}
              {isProcessing ? "Processing..." : "Upload & Process"}
            </button>
          </div>
        </section>

        {/* Section 3: Processing state */}
        {stage !== "idle" && (
          <section
            aria-label="Processing status"
            className="rounded-xl border border-stone-200 bg-white p-6 shadow-xs"
          >
            <h2 className="text-sm font-semibold text-stone-900">Processing Pipeline</h2>
            <ol className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
              {(Object.keys(STAGE_LABELS) as Exclude<ProcessingStage, "idle">[]).map((key) => {
                const order = Object.keys(STAGE_LABELS);
                const currentIdx = order.indexOf(stage);
                const itemIdx = order.indexOf(key);
                const isDone = stage === "completed" || itemIdx < currentIdx;
                const isCurrent = stage !== "completed" && key === stage;

                return (
                  <li
                    key={key}
                    className={`flex items-center gap-2.5 rounded-md px-3 py-2 text-sm ${
                      isCurrent
                        ? "bg-amber-50 font-medium text-amber-900"
                        : isDone
                          ? "bg-emerald-50 text-emerald-800"
                          : "bg-stone-50 text-stone-400"
                    }`}
                  >
                    {isDone ? (
                      <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                    ) : isCurrent ? (
                      <Loader2 className="h-4 w-4 shrink-0 animate-spin text-amber-600" />
                    ) : (
                      <span className="h-2 w-2 rounded-full bg-stone-300" />
                    )}
                    <span>{STAGE_LABELS[key]}</span>
                  </li>
                );
              })}
            </ol>
          </section>
        )}

        {/* Warnings */}
        {result && result.warnings.length > 0 && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            <div className="flex items-center gap-2 font-medium">
              <AlertTriangle className="h-4 w-4" />
              <span>Processing Warnings</span>
            </div>
            <ul className="mt-1 list-disc pl-5 space-y-1">
              {result.warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Section 4: Recipe results */}
        {result && (
          <section id="recipe" className="rounded-xl border border-stone-200 bg-white p-6 shadow-xs">
            <div className="flex flex-wrap items-start justify-between gap-2 border-b border-stone-100 pb-4">
              <div>
                <h2 className="text-xl font-bold text-stone-900">{result.recipe.title}</h2>
                <p className="mt-1 text-sm text-stone-600">{result.recipe.description}</p>
              </div>
              <div className="flex flex-wrap gap-2 text-xs">
                {result.metadata.detected_language && (
                  <span className="rounded-full bg-sky-50 px-2.5 py-1 font-medium text-sky-800">
                    Language: {result.metadata.detected_language}
                    {result.metadata.language_probability != null
                      ? ` (${Math.round(result.metadata.language_probability * 100)}%)`
                      : ""}
                  </span>
                )}
                <span className="rounded-full bg-stone-100 px-2.5 py-1 font-medium text-stone-700">
                  Duration: {formatTime(result.metadata.duration_seconds)}
                </span>
                {result.recipe.cuisine_or_language && (
                  <span className="rounded-full bg-stone-100 px-2.5 py-1 font-medium text-stone-700">
                    {result.recipe.cuisine_or_language}
                  </span>
                )}
                <span className="rounded-full bg-amber-100 px-2.5 py-1 font-medium text-amber-800">
                  Mode: {result.metadata.mode === "multimodal" ? "Multimodal" : "Audio-only"}
                </span>
                {result.metadata.pdf_url && (
                  <a
                    href={`${import.meta.env.VITE_API_BASE_URL || ""}${result.metadata.pdf_url}`}
                    download
                    className="inline-flex items-center gap-1.5 rounded-full bg-stone-900 px-3 py-1 font-medium text-white hover:bg-stone-800"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download PDF
                  </a>
                )}
              </div>
            </div>

            {/* Ingredients */}
            <div className="mt-6">
              <h3 className="text-sm font-semibold uppercase tracking-wider text-stone-500">
                Ingredients
              </h3>
              <ul className="mt-3 divide-y divide-stone-100 rounded-lg border border-stone-200">
                {result.recipe.ingredients.map((ing, idx) => (
                  <li key={idx} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-sm">
                    <span className="font-medium text-stone-900">{ing.name}</span>
                    <span className="text-stone-600">
                      {ing.is_unspecified ? (
                        <span className="rounded bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800">
                          As required {ing.original_expression ? `("${ing.original_expression}")` : ""}
                        </span>
                      ) : (
                        `${ing.quantity ?? ""} ${ing.unit ?? ""}`.trim()
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            </div>

            {/* Cooking Steps */}
            <div className="mt-6">
              <h3 className="text-sm font-semibold uppercase tracking-wider text-stone-500">
                Cooking Steps
              </h3>
              <ol className="mt-3 space-y-4">
                {result.recipe.steps.map((step) => (
                  <li key={step.step_number} className="rounded-lg border border-stone-200 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold uppercase tracking-wide text-amber-700">
                        Step {step.step_number}
                        {step.estimated_stage ? ` · ${step.estimated_stage}` : ""}
                      </span>
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        {step.evidence_sources.includes("audio") && (
                          <span className="inline-flex items-center gap-1 rounded bg-stone-100 px-2 py-0.5 text-stone-700">
                            <Mic className="h-3 w-3" /> Audio
                          </span>
                        )}
                        {step.evidence_sources.includes("visual") && (
                          <span className="inline-flex items-center gap-1 rounded bg-sky-50 px-2 py-0.5 text-sky-800">
                            <Eye className="h-3 w-3" /> Visual
                          </span>
                        )}
                        <span
                          className={`rounded px-2 py-0.5 font-medium ${
                            step.confidence === "high"
                              ? "bg-emerald-50 text-emerald-800"
                              : step.confidence === "medium"
                                ? "bg-amber-50 text-amber-800"
                                : "bg-red-50 text-red-800"
                          }`}
                        >
                          {step.confidence} confidence
                        </span>
                      </div>
                    </div>

                    <p className="mt-2 text-sm text-stone-800">{step.instruction}</p>

                    {step.visual_cue && (
                      <p className="mt-2 text-xs text-sky-800">
                        <strong>Visual cue:</strong> {step.visual_cue}
                      </p>
                    )}

                    {step.timestamps.length > 0 && (
                      <div className="mt-2 flex items-center gap-1.5 text-xs text-stone-500">
                        <Clock className="h-3.5 w-3.5" />
                        <span>Timestamps: {step.timestamps.map(formatTime).join(", ")}</span>
                      </div>
                    )}
                  </li>
                ))}
              </ol>
            </div>
          </section>
        )}

        {/* Section 5: Uncertainty panel */}
        {result && (
          <section
            aria-label="Uncertainties and missing information"
            className="rounded-xl border border-amber-200 bg-white p-6 shadow-xs"
          >
            <h2 className="text-base font-semibold text-stone-900">
              Uncertainties & Missing Information
            </h2>
            <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <h3 className="text-xs font-semibold uppercase text-stone-500">
                  Missing Quantities
                </h3>
                <ul className="mt-1.5 list-disc pl-4 text-sm text-stone-700 space-y-1">
                  {result.recipe.uncertainties.missing_quantities.length > 0 ? (
                    result.recipe.uncertainties.missing_quantities.map((item, i) => (
                      <li key={i}>{item}</li>
                    ))
                  ) : (
                    <li className="list-none text-stone-400">None reported</li>
                  )}
                </ul>
              </div>

              <div>
                <h3 className="text-xs font-semibold uppercase text-stone-500">
                  Ambiguous Instructions
                </h3>
                <ul className="mt-1.5 list-disc pl-4 text-sm text-stone-700 space-y-1">
                  {result.recipe.uncertainties.ambiguous_instructions.length > 0 ? (
                    result.recipe.uncertainties.ambiguous_instructions.map((item, i) => (
                      <li key={i}>{item}</li>
                    ))
                  ) : (
                    <li className="list-none text-stone-400">None reported</li>
                  )}
                </ul>
              </div>

              <div>
                <h3 className="text-xs font-semibold uppercase text-stone-500">
                  Unsupported Visual Claims
                </h3>
                <ul className="mt-1.5 list-disc pl-4 text-sm text-stone-700 space-y-1">
                  {result.recipe.uncertainties.unsupported_visual_claims.length > 0 ? (
                    result.recipe.uncertainties.unsupported_visual_claims.map((item, i) => (
                      <li key={i}>{item}</li>
                    ))
                  ) : (
                    <li className="list-none text-stone-400">None reported</li>
                  )}
                </ul>
              </div>

              <div>
                <h3 className="text-xs font-semibold uppercase text-stone-500">
                  Clarification Questions
                </h3>
                <ul className="mt-1.5 list-disc pl-4 text-sm text-stone-700 space-y-1">
                  {result.recipe.uncertainties.clarification_questions.length > 0 ? (
                    result.recipe.uncertainties.clarification_questions.map((item, i) => (
                      <li key={i}>{item}</li>
                    ))
                  ) : (
                    <li className="list-none text-stone-400">None reported</li>
                  )}
                </ul>
              </div>
            </div>
          </section>
        )}

        {/* Section 6: Collapsible Transcript */}
        {result && (
          <section className="rounded-xl border border-stone-200 bg-white shadow-xs">
            <button
              type="button"
              onClick={() => setTranscriptOpen((prev) => !prev)}
              className="flex w-full items-center justify-between px-6 py-4 text-left text-sm font-semibold text-stone-900"
            >
              <span>Speech Transcript ({result.transcript_segments.length} segments)</span>
              {transcriptOpen ? (
                <ChevronUp className="h-4 w-4 text-stone-500" />
              ) : (
                <ChevronDown className="h-4 w-4 text-stone-500" />
              )}
            </button>

            {transcriptOpen && (
              <div className="border-t border-stone-100 px-6 py-4 space-y-2">
                {result.transcript_segments.map((seg, i) => (
                  <div key={i} className="flex gap-3 text-sm">
                    <span className="shrink-0 font-mono text-xs text-stone-400">
                      [{formatTime(seg.start)} - {formatTime(seg.end)}]
                    </span>
                    <span className="text-stone-700">{seg.text}</span>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
