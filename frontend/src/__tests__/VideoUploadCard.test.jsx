import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { VideoUploadCard } from "../components/upload/VideoUploadCard";

class MockXMLHttpRequest {
  static instances = [];

  constructor() {
    this.upload = {};
    this.status = 0;
    this.responseText = "";
    this.aborted = false;
    MockXMLHttpRequest.instances.push(this);
  }

  open(method, url) {
    this.method = method;
    this.url = url;
  }

  setRequestHeader() {}

  send(body) {
    this.body = body;
  }

  abort() {
    this.aborted = true;
    if (this.onabort) {
      this.onabort();
    }
  }

  emitProgress(loaded, total) {
    if (this.upload.onprogress) {
      this.upload.onprogress({
        lengthComputable: true,
        loaded,
        total,
      });
    }
  }

  emitLoad(status, payload) {
    this.status = status;
    this.responseText = JSON.stringify(payload);
    if (this.onload) {
      this.onload();
    }
  }
}

describe("VideoUploadCard", () => {
  afterEach(() => {
    MockXMLHttpRequest.instances = [];
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("rejects unsupported file extensions before uploading", () => {
    render(<VideoUploadCard />);

    const input = screen.getByLabelText("Choose cooking video file");
    const badFile = new File(["hello"], "recipe_notes.txt", { type: "text/plain" });
    fireEvent.change(input, { target: { files: [badFile] } });

    expect(screen.getByRole("alert")).toHaveTextContent("Unsupported file type");
    expect(screen.queryByRole("button", { name: /upload video/i })).not.toBeInTheDocument();
  });

  it("rejects empty and oversized files on selection", () => {
    render(<VideoUploadCard maxUploadBytes={100} />);
    const input = screen.getByLabelText("Choose cooking video file");

    const emptyFile = new File([], "empty.mp4", { type: "video/mp4" });
    fireEvent.change(input, { target: { files: [emptyFile] } });
    expect(screen.getByRole("alert")).toHaveTextContent("empty (0 bytes)");

    const largeFile = new File([new Uint8Array(256)], "big.mp4", {
      type: "video/mp4",
    });
    fireEvent.change(input, { target: { files: [largeFile] } });
    expect(screen.getByRole("alert")).toHaveTextContent(
      /too large to upload\. please choose a smaller cooking video/i
    );
  });

  it("uploads a valid video, tracks real progress, and shows server response", async () => {
    vi.stubGlobal("XMLHttpRequest", MockXMLHttpRequest);
    const originalCreateObjectURL = URL.createObjectURL;
    const originalRevokeObjectURL = URL.revokeObjectURL;
    URL.createObjectURL = vi.fn(() => "blob:mock-cooking-video");
    URL.revokeObjectURL = vi.fn();

    try {
      render(<VideoUploadCard />);
      const input = screen.getByLabelText("Choose cooking video file");
      const videoFile = new File([new Uint8Array(1024)], "dal_tadka.mp4", {
        type: "video/mp4",
      });

      fireEvent.change(input, { target: { files: [videoFile] } });

      expect(screen.getByText("dal_tadka.mp4")).toBeInTheDocument();
      expect(screen.getByText("1.00 KB")).toBeInTheDocument();

      fireEvent.click(screen.getByRole("button", { name: /upload video/i }));

      expect(MockXMLHttpRequest.instances).toHaveLength(1);
      const xhr = MockXMLHttpRequest.instances[0];
      expect(xhr.method).toBe("POST");
      expect(xhr.url).toBe("/api/videos/upload");

      act(() => {
        xhr.emitProgress(512, 1024);
      });
      await waitFor(() => {
        expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "50");
      });

      act(() => {
        xhr.emitLoad(201, {
          video_id: "vid-1234",
          original_filename: "dal_tadka.mp4",
          storage_key: "videos/2026/12/vid-1234.mp4",
          file_size_bytes: 1024,
          mime_type: "video/mp4",
          uploaded_at: "2026-12-17T11:00:00Z",
          status: "uploaded",
        });
      });

      await waitFor(() => {
        expect(screen.getByText("Video validated and stored")).toBeInTheDocument();
      });
      expect(screen.queryByText(/max 200 mb/i)).not.toBeInTheDocument();
      expect(screen.queryByText("vid-1234")).not.toBeInTheDocument();
      expect(
        screen.queryByText("videos/2026/12/vid-1234.mp4")
      ).not.toBeInTheDocument();
      expect(
        screen.getByLabelText("Uploaded cooking video preview")
      ).toBeInTheDocument();

      // Verify real duration display when <video> metadata loads and Replace video resets cleanly
      const previewVideo = screen.getByLabelText("Uploaded cooking video preview");
      Object.defineProperty(previewVideo, "duration", {
        value: 75,
        configurable: true,
      });
      fireEvent.loadedMetadata(previewVideo);
      expect(screen.getByText("1:15")).toBeInTheDocument();

      fireEvent.click(screen.getByRole("button", { name: /replace video/i }));
      expect(screen.getByText("Drop your cooking video here")).toBeInTheDocument();
    } finally {
      URL.createObjectURL = originalCreateObjectURL;
      URL.revokeObjectURL = originalRevokeObjectURL;
    }
  });

  it("displays backend validation error responses cleanly", async () => {
    vi.stubGlobal("XMLHttpRequest", MockXMLHttpRequest);

    render(<VideoUploadCard />);
    const input = screen.getByLabelText("Choose cooking video file");
    const spoofedFile = new File([new Uint8Array(64)], "spoofed.mp4", {
      type: "video/mp4",
    });

    fireEvent.change(input, { target: { files: [spoofedFile] } });
    fireEvent.click(screen.getByRole("button", { name: /upload video/i }));

    const xhr = MockXMLHttpRequest.instances[0];
    act(() => {
      xhr.emitLoad(400, {
        status: "error",
        error: {
          code: "unsupported_file_content",
          message: "File content is not a valid MP4, MOV, or WebM video.",
        },
      });
    });

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "File content is not a valid MP4, MOV, or WebM video."
      );
    });
  });

  it("supports cancelling an active upload", async () => {
    vi.stubGlobal("XMLHttpRequest", MockXMLHttpRequest);

    render(<VideoUploadCard />);
    const input = screen.getByLabelText("Choose cooking video file");
    const videoFile = new File([new Uint8Array(512)], "sambar.webm", {
      type: "video/webm",
    });

    fireEvent.change(input, { target: { files: [videoFile] } });
    fireEvent.click(screen.getByRole("button", { name: /upload video/i }));

    const cancelBtn = screen.getByRole("button", { name: /cancel upload/i });
    fireEvent.click(cancelBtn);

    expect(MockXMLHttpRequest.instances[0].aborted).toBe(true);
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Upload cancelled.");
    });
  });
});
