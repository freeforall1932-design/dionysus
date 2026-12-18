/**
 * Public contracts for the rescue engine.
 *
 * Everything here is deliberately DOM-typed (no Node types) so the same source
 * compiles for a userscript sandbox, a page console and a browser extension.
 */

export type DownloadMode = "fast" | "hq";
export type ImageFormat = "jpeg" | "png";
export type TextMode = "off" | "invisible" | "visible";
export type CaptureSource = "dom-canvas" | "pdfjs-raster";

export interface ScanOptions {
  /** Only images whose `src` starts with one of these prefixes are considered. */
  prefixes?: string[];
  minWidth?: number;
  minHeight?: number;
  root?: ParentNode | null;
  /** Restrict to the viewer's main content region (`[role="main"]`). */
  mustBeInMain?: boolean;
}

export interface PageCandidate {
  /** Stable identity: page number when the viewer exposes one, else container/src. */
  key: string;
  pageNumber: number | null;
  src: string;
  width: number;
  height: number;
  element?: HTMLImageElement | null;
}

export interface CapturedPage {
  canvas: HTMLCanvasElement;
  width: number;
  height: number;
  /** Rasterisation source actually used for this page. */
  source: CaptureSource;
  /** Interleaved RGBA, set only when the download bridge needs pixels. */
  pixels?: Uint8ClampedArray | null;
  textItems?: TextItem[] | null;
}

export interface TextItem {
  text: string;
  /** PDF user-space baseline origin, in points, from the bottom-left corner. */
  x: number;
  y: number;
  width: number;
  height: number;
  fontSize: number;
}

export interface PagePlan {
  index: number;
  pageNumber: number | null;
  /** CSS width/height the page occupies in the viewer's document coordinates. */
  cssWidth: number;
  cssHeight: number;
  /** Coordinate space the CSS dimensions refer to (null when unknown). */
  viewBox: { width: number; height: number } | null;
  rotation: number;
  candidate: PageCandidate | null;
  synthetic: boolean;
}

export interface ViewerInfo {
  kind: "drive-pdf" | "docs-preview" | "google-viewer" | "generic";
  container: HTMLElement | null;
  pageElements: number;
  scrollContainer: HTMLElement | null;
  expectedPages: number | null;
  /** True when a raw PDF byte stream looks reachable (preflight). */
  rawPdfReachable: boolean;
  docUrl: string;
}

export type ProgressPhase =
  | "planning"
  | "preflight"
  | "scrolling"
  | "zooming"
  | "capturing"
  | "assembling"
  | "saving"
  | "done";

export interface ProgressEvent {
  phase: ProgressPhase;
  current?: number;
  total?: number;
  detail?: string;
  pageCount?: number;
  degradedPages?: number;
  bytes?: number;
  error?: unknown;
}

export type ProgressHandler = (event: ProgressEvent) => void;

export interface DownloadOptions {
  mode?: DownloadMode;
  /** "jpeg" is ~5x smaller than PNG for the same perceived quality. */
  imageFormat?: ImageFormat;
  /** 0..1 for JPEG. Ignored for PNG. */
  imageQuality?: number;
  /** Skip pages bigger than this on the long edge (upright, so rotation-invariant). */
  maxLongEdge?: number;
  /** Sample every Nth page (1 = all pages). Handy for checking a huge file. */
  pageStride?: number;
  pages?: number[] | null;
  /** Join pages into one PDF, keep each page as its own file, or do both. */
  output?: "pdf" | "images" | "both";
  /** Overlay the viewer's text layer as invisible, searchable text. */
  text?: TextMode;
  /** Rotate the viewer for a re-render so far-off-screen pages rasterise. */
  primeAllPages?: boolean;
  /** Try renaming the document to a copy first (when your account allows it). */
  tryNativeCopy?: boolean;
  /** Ask the userscript manager for a native download instead of a blob anchor. */
  preferNativeDownload?: boolean;
  saveAs?: boolean;
  filename?: string;
  expectedPageCount?: number | null;
  scrollDelay?: number;
  zoomControls?: boolean;
  onProgress?: ProgressHandler;
  signal?: AbortSignal;
  scanOptions?: ScanOptions;
  root?: ParentNode | null;
}

export interface DownloadResult {
  filename: string;
  pageCount: number;
  /** Pages kept at lower resolution because the viewer never re-rendered them. */
  degradedPages: number;
  mode: DownloadMode;
  source: CaptureSource | "mixed";
  bytes: number;
  /** PDFBENCH text-fidelity estimate, 0..1. */
  textFidelity: number;
  /** What writeFile() actually had to do. */
  transport: "native-download" | "anchor-download" | "none";
  pages: Array<{ pageNumber: number | null; width: number; height: number; bytes: number }>;
}

export interface PreflightReport {
  kind: ViewerInfo["kind"];
  expectedPages: number | null;
  visiblePages: number;
  /** Non-destructive strategies that would probably work in this viewer. */
  suggestions: string[];
  rawPdfUrl: string | null;
  docUrl: string;
}

export interface RescueBridge {
  /** Returns a PDF built from raw page pixels using a pure-JS encoder (no blob UI). */
  pixelsToPdf?: (
    pages: Array<{ width: number; height: number; pixels: Uint8ClampedArray }>,
    options: { quality: number },
  ) => Promise<Uint8Array> | Uint8Array;
  /** Hand bytes to the userscript manager's downloader. */
  saveFile?: (data: Uint8Array, filename: string, mime: string) => Promise<boolean>;
}
