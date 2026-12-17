/**
 * Drag-and-drop Resume Upload + Real-Time Event Pipeline Poller (XSS-safe DOM rendering).
 */

document.addEventListener("DOMContentLoaded", () => {
  const dropZone = document.getElementById("taiDropZone");
  const fileInput = document.getElementById("resumeFileInput");
  const uploadForm = document.getElementById("taiUploadForm");
  const fileInfoEl = document.getElementById("selectedFileInfo");
  const errorAlert = document.getElementById("uploadErrorAlert");
  const progressWrap = document.getElementById("uploadProgressWrap");
  const progressBar = document.getElementById("uploadProgressBar");
  const progressLabel = document.getElementById("uploadProgressLabel");
  const pipelineCard = document.getElementById("pipelineStatusCard");
  const eventListEl = document.getElementById("pipelineEventsList");
  const viewAnalysisBtn = document.getElementById("viewAnalysisBtn");
  const submitBtn = document.getElementById("uploadSubmitBtn");

  if (!dropZone || !fileInput || !uploadForm) return;

  const MAX_BYTES = 5 * 1024 * 1024;
  const ALLOWED_EXT = ["pdf", "docx", "txt"];

  const showError = (msg) => {
    if (!errorAlert) return;
    errorAlert.textContent = msg;
    errorAlert.classList.remove("d-none");
  };

  const clearError = () => {
    if (!errorAlert) return;
    errorAlert.textContent = "";
    errorAlert.classList.add("d-none");
  };

  const validateClientFile = (file) => {
    if (!file) return "Please select a resume file first.";
    const parts = file.name.split(".");
    const ext = parts.length > 1 ? parts.pop().toLowerCase() : "";
    if (!ALLOWED_EXT.includes(ext)) {
      return "Unsupported format. Please upload a PDF, DOCX, or TXT resume.";
    }
    if (file.size === 0) return "Selected file is empty.";
    if (file.size > MAX_BYTES) {
      return "File size exceeds the 5 MB upload limit.";
    }
    return null;
  };

  const setSelectedFile = (file) => {
    clearError();
    const err = validateClientFile(file);
    if (err) {
      showError(err);
      if (fileInfoEl) fileInfoEl.classList.add("d-none");
      return false;
    }
    if (fileInfoEl) {
      const kb = (file.size / 1024).toFixed(1);
      fileInfoEl.replaceChildren();
      const strong = document.createElement("strong");
      strong.textContent = file.name;
      fileInfoEl.appendChild(strong);
      fileInfoEl.appendChild(document.createTextNode(` \u00B7 ${kb} KB ready for extraction`));
      fileInfoEl.classList.remove("d-none");
    }
    return true;
  };

  dropZone.addEventListener("click", () => fileInput.click());
  dropZone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });

  fileInput.addEventListener("change", () => {
    if (fileInput.files.length > 0) {
      setSelectedFile(fileInput.files[0]);
    }
  });

  ["dragenter", "dragover"].forEach((evt) => {
    dropZone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropZone.classList.add("dragover");
    });
  });

  ["dragleave", "drop"].forEach((evt) => {
    dropZone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropZone.classList.remove("dragover");
    });
  });

  dropZone.addEventListener("drop", (e) => {
    const files = e.dataTransfer?.files;
    if (files && files.length > 0) {
      fileInput.files = files;
      setSelectedFile(files[0]);
    }
  });

  const renderEvents = (data) => {
    if (!eventListEl) return;
    eventListEl.replaceChildren();
    (data.events || []).forEach((ev) => {
      const badgeClass =
        ev.event_status === "success"
          ? "bg-success-subtle text-success"
          : ev.event_status === "warning"
          ? "bg-warning-subtle text-warning"
          : "bg-danger-subtle text-danger";

      const li = document.createElement("li");
      li.className = "list-group-item d-flex justify-content-between align-items-start gap-2 px-0 border-0 border-bottom";

      const left = document.createElement("div");
      const title = document.createElement("div");
      title.className = "fw-semibold small text-dark";
      title.textContent = ev.event_type || "";
      const details = document.createElement("div");
      details.className = "text-muted small";
      details.textContent = ev.event_details || "";
      left.appendChild(title);
      left.appendChild(details);

      const badge = document.createElement("span");
      badge.className = `badge ${badgeClass} rounded-pill text-capitalize`;
      badge.textContent = ev.event_status || "";

      li.appendChild(left);
      li.appendChild(badge);
      eventListEl.appendChild(li);
    });
  };

  const pollStatus = (statusUrl, analysisUrl) => {
    const timer = setInterval(async () => {
      try {
        const res = await fetch(statusUrl, { headers: { Accept: "application/json" } });
        if (!res.ok) throw new Error("Polling error");
        const data = await res.json();
        renderEvents(data);

        if (data.processing_status === "completed") {
          clearInterval(timer);
          if (progressBar) {
            progressBar.style.width = "100%";
            progressBar.classList.remove("progress-bar-animated");
            progressBar.classList.add("bg-success");
          }
          if (progressLabel) {
            progressLabel.textContent = `Completed! Overall Score: ${data.overall_score ?? "-"}/100`;
          }
          if (viewAnalysisBtn) {
            viewAnalysisBtn.href = analysisUrl;
            viewAnalysisBtn.classList.remove("d-none");
          }
          if (submitBtn) submitBtn.disabled = false;
        } else if (data.processing_status === "failed" || data.processing_status === "ocr_required") {
          clearInterval(timer);
          if (progressBar) {
            progressBar.style.width = "100%";
            progressBar.classList.remove("progress-bar-animated");
            progressBar.classList.add(data.processing_status === "ocr_required" ? "bg-warning" : "bg-danger");
          }
          if (progressLabel) {
            progressLabel.textContent =
              data.processing_status === "ocr_required" ? "OCR Required" : "Processing Failed";
          }
          showError(data.error_message || "Resume processing failed.");
          if (viewAnalysisBtn) {
            viewAnalysisBtn.href = analysisUrl;
            viewAnalysisBtn.textContent = "Inspect Event Details";
            viewAnalysisBtn.classList.remove("d-none");
          }
          if (submitBtn) submitBtn.disabled = false;
        }
      } catch {
        clearInterval(timer);
        if (submitBtn) submitBtn.disabled = false;
      }
    }, 600);
  };

  uploadForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearError();
    const file = fileInput.files[0];
    const err = validateClientFile(file);
    if (err) {
      showError(err);
      return;
    }

    const formData = new FormData(uploadForm);
    const csrf = window.TalentAI?.getCsrfToken?.() || "";
    if (submitBtn) submitBtn.disabled = true;
    if (progressWrap) progressWrap.classList.remove("d-none");
    if (progressBar) {
      progressBar.style.width = "35%";
      progressBar.className = "progress-bar progress-bar-striped progress-bar-animated";
    }
    if (progressLabel) progressLabel.textContent = "Uploading and validating file...";
    if (viewAnalysisBtn) viewAnalysisBtn.classList.add("d-none");

    try {
      const response = await fetch(uploadForm.action, {
        method: "POST",
        body: formData,
        headers: {
          "X-Requested-With": "XMLHttpRequest",
          "X-CSRFToken": csrf,
          Accept: "application/json",
        },
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        showError(payload.error || "Upload failed. Please check the file and try again.");
        if (progressWrap) progressWrap.classList.add("d-none");
        if (submitBtn) submitBtn.disabled = false;
        return;
      }

      if (progressBar) progressBar.style.width = "65%";
      if (progressLabel) progressLabel.textContent = "Running event-driven extraction & scoring pipeline...";
      if (pipelineCard) pipelineCard.classList.remove("d-none");

      pollStatus(payload.status_url, payload.analysis_url);
    } catch {
      showError("Network error while uploading resume.");
      if (submitBtn) submitBtn.disabled = false;
    }
  });
});
